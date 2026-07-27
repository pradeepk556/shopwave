"""Redis async client with connection pooling, caching helpers, and rate limiting."""
from __future__ import annotations

import json
import logging
from typing import Any

import redis.asyncio as aioredis
from opentelemetry import trace

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class RedisClient:
    """
    Production Redis client wrapper.
    - Async connection pool
    - JSON serialization helpers
    - Cache-aside pattern helpers
    - Token-bucket rate limiting
    - Distributed session management
    """

    def __init__(self, url: str, max_connections: int = 50, decode_responses: bool = True) -> None:
        self._url = url
        self._pool = aioredis.ConnectionPool.from_url(
            url,
            max_connections=max_connections,
            decode_responses=decode_responses,
        )
        self._client: aioredis.Redis = aioredis.Redis(connection_pool=self._pool)

    async def ping(self) -> bool:
        try:
            return await self._client.ping()
        except Exception:  # noqa: BLE001
            return False

    async def close(self) -> None:
        await self._pool.aclose()

    # ── Generic get/set ────────────────────────────────────────────────────────

    async def get(self, key: str) -> str | None:
        return await self._client.get(key)

    async def set(self, key: str, value: str, ttl: int | None = None) -> None:
        if ttl:
            await self._client.setex(key, ttl, value)
        else:
            await self._client.set(key, value)

    async def delete(self, *keys: str) -> int:
        return await self._client.delete(*keys)

    async def exists(self, key: str) -> bool:
        return bool(await self._client.exists(key))

    async def expire(self, key: str, ttl: int) -> None:
        await self._client.expire(key, ttl)

    async def ttl(self, key: str) -> int:
        return await self._client.ttl(key)

    # ── JSON helpers ───────────────────────────────────────────────────────────

    async def get_json(self, key: str) -> Any | None:
        value = await self._client.get(key)
        if value is None:
            return None
        return json.loads(value)

    async def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        serialized = json.dumps(value, default=str)
        await self.set(key, serialized, ttl)

    # ── Cache-aside pattern ────────────────────────────────────────────────────

    async def get_or_set(self, key: str, fetch_fn: Any, ttl: int = 300) -> Any:
        """Cache-aside: return cached value or fetch, store, and return."""
        cached = await self.get_json(key)
        if cached is not None:
            return cached
        value = await fetch_fn()
        if value is not None:
            await self.set_json(key, value, ttl)
        return value

    async def invalidate_pattern(self, pattern: str) -> int:
        """Scan and delete keys matching a pattern."""
        deleted = 0
        async for key in self._client.scan_iter(match=pattern, count=100):
            await self._client.delete(key)
            deleted += 1
        return deleted

    # ── Token-bucket rate limiter ──────────────────────────────────────────────

    RATE_LIMIT_SCRIPT = """
    local key = KEYS[1]
    local capacity = tonumber(ARGV[1])
    local refill_rate = tonumber(ARGV[2])
    local now = tonumber(ARGV[3])
    local requested = tonumber(ARGV[4])

    local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
    local tokens = tonumber(bucket[1]) or capacity
    local last_refill = tonumber(bucket[2]) or now

    local elapsed = now - last_refill
    local refill = elapsed * refill_rate
    tokens = math.min(capacity, tokens + refill)

    if tokens >= requested then
        tokens = tokens - requested
        redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
        redis.call('EXPIRE', key, math.ceil(capacity / refill_rate) + 1)
        return 1
    else
        redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
        redis.call('EXPIRE', key, math.ceil(capacity / refill_rate) + 1)
        return 0
    end
    """

    async def is_rate_limited(
        self,
        identifier: str,
        capacity: int = 100,
        refill_rate: float = 1.0,
        requested: int = 1,
    ) -> bool:
        """
        Token-bucket rate limiter.
        Returns True if request is rate-limited (denied), False if allowed.
        """
        import time
        key = f"rate_limit:{identifier}"
        now = time.time()
        script = self._client.register_script(self.RATE_LIMIT_SCRIPT)
        result = await script(keys=[key], args=[capacity, refill_rate, now, requested])
        return result == 0

    # ── Session management ────────────────────────────────────────────────────

    async def set_session(self, session_id: str, data: dict[str, Any], ttl: int = 3600) -> None:
        key = f"session:{session_id}"
        await self.set_json(key, data, ttl)

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        return await self.get_json(f"session:{session_id}")

    async def delete_session(self, session_id: str) -> None:
        await self.delete(f"session:{session_id}")

    # ── Token blacklist (for JWT invalidation) ────────────────────────────────

    async def blacklist_token(self, jti: str, ttl: int) -> None:
        await self.set(f"blacklist:{jti}", "1", ttl)

    async def is_token_blacklisted(self, jti: str) -> bool:
        return await self.exists(f"blacklist:{jti}")

    # ── Pub/Sub (for WebSocket fan-out) ──────────────────────────────────────

    async def publish(self, channel: str, message: Any) -> None:
        await self._client.publish(channel, json.dumps(message, default=str))

    def pubsub(self) -> aioredis.client.PubSub:
        return self._client.pubsub()

    # ── Health check ──────────────────────────────────────────────────────────

    async def health_check(self) -> dict[str, Any]:
        try:
            latency_start = __import__("time").perf_counter()
            await self._client.ping()
            latency_ms = (__import__("time").perf_counter() - latency_start) * 1000
            info = await self._client.info("server")
            return {
                "status": "healthy",
                "latency_ms": round(latency_ms, 2),
                "redis_version": info.get("redis_version"),
            }
        except Exception as exc:  # noqa: BLE001
            return {"status": "unhealthy", "error": str(exc)}
