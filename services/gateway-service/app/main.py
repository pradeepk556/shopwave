"""API Gateway — JWT verification, rate limiting, circuit breaker, reverse proxy."""
from __future__ import annotations

import logging
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from jose import JWTError, jwt
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic_settings import BaseSettings, SettingsConfigDict
from shopwave_shared.exceptions.base import (
    ShopWaveException,
)
from shopwave_shared.middleware.logging import configure_logging
from shopwave_shared.redis.client import RedisClient
from shopwave_shared.tracing.setup import instrument_app, setup_tracing
from tenacity import AsyncRetrying, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class GatewaySettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    SERVICE_NAME: str = "gateway-service"
    ENVIRONMENT: str = "production"
    LOG_LEVEL: str = "INFO"
    REDIS_URL: str = "redis://:redis_secret_2024@redis:6379/0"
    JWT_ALGORITHM: str = "RS256"
    AUTH_SERVICE_URL: str = "http://auth-service:8001"
    USER_SERVICE_URL: str = "http://user-service:8002"
    PRODUCT_SERVICE_URL: str = "http://product-service:8003"
    ORDER_SERVICE_URL: str = "http://order-service:8004"
    PAYMENT_SERVICE_URL: str = "http://payment-service:8005"
    NOTIFICATION_SERVICE_URL: str = "http://notification-service:8006"
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://otel-collector:4317"
    ALLOWED_ORIGINS: str | list[str] = ["http://localhost:3000"]


settings = GatewaySettings()
configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL, settings.ENVIRONMENT)

# Route prefix → upstream URL mapping
ROUTES: dict[str, str] = {
    "/api/v1/auth":          settings.AUTH_SERVICE_URL,
    "/api/v1/users":         settings.USER_SERVICE_URL,
    "/api/v1/products":      settings.PRODUCT_SERVICE_URL,
    "/api/v1/orders":        settings.ORDER_SERVICE_URL,
    "/api/v1/payments":      settings.PAYMENT_SERVICE_URL,
    "/api/v1/notifications": settings.NOTIFICATION_SERVICE_URL,
}

# Public paths that don't require JWT
PUBLIC_PATHS = {
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/refresh",
    "/api/v1/auth/public-key",
    "/api/v1/products",          # read-only product listing
    "/health",
    "/metrics",
    "/docs",
    "/openapi.json",
}

_jwt_public_key: str | None = None


async def _get_public_key(http: httpx.AsyncClient, force_refresh: bool = False) -> str:
    global _jwt_public_key
    if _jwt_public_key and not force_refresh:
        return _jwt_public_key
    resp = await http.get(f"{settings.AUTH_SERVICE_URL}/api/v1/auth/public-key")
    resp.raise_for_status()
    _jwt_public_key = resp.json()["public_key"]
    return _jwt_public_key


def _resolve_upstream(path: str) -> str | None:
    for prefix, url in ROUTES.items():
        if path.startswith(prefix):
            return url
    return None


def _is_public(path: str, method: str) -> bool:
    if path in PUBLIC_PATHS:
        return True
    # GET /api/v1/products* is public (catalog browsing)
    return path.startswith("/api/v1/products") and method == "GET"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    setup_tracing(settings.SERVICE_NAME, settings.OTEL_EXPORTER_OTLP_ENDPOINT, settings.ENVIRONMENT)
    redis = RedisClient(url=settings.REDIS_URL)
    app.state.redis = redis
    http = httpx.AsyncClient(timeout=30.0, limits=httpx.Limits(max_connections=200))
    app.state.http = http
    # Pre-load public key
    try:
        await _get_public_key(http)
        logger.info("JWT public key loaded from auth-service")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not pre-load JWT public key", extra={"error": str(exc)})
    logger.info("Gateway Service started")
    yield
    await http.aclose()
    await redis.close()
    logger.info("Gateway Service shutdown")


app = FastAPI(title="ShopWave API Gateway", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.middleware("http")
async def gateway_middleware(request: Request, call_next) -> Response:
    path = request.url.path
    method = request.method
    start = time.perf_counter()

    # ── Rate limiting ───────────────────────────────────────────────────────
    client_ip = request.client.host if request.client else "unknown"
    redis: RedisClient = request.app.state.redis
    if await redis.is_rate_limited(
        identifier=client_ip,
        capacity=settings.RATE_LIMIT_REQUESTS,
        refill_rate=settings.RATE_LIMIT_REQUESTS / settings.RATE_LIMIT_WINDOW_SECONDS,
    ):
        logger.warning("Rate limit exceeded", extra={"ip": client_ip, "path": path})
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"error": "RATE_LIMIT_EXCEEDED", "message": "Too many requests."},
        )

    # ── JWT authentication ──────────────────────────────────────────────────
    if not _is_public(path, method):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": "UNAUTHORIZED", "message": "Bearer token required."},
            )
        token = auth_header.split(" ", 1)[1]
        try:
            public_key = await _get_public_key(request.app.state.http)
            payload = jwt.decode(token, public_key, algorithms=[settings.JWT_ALGORITHM])
        except JWTError:
            try:
                public_key = await _get_public_key(request.app.state.http, force_refresh=True)
                payload = jwt.decode(token, public_key, algorithms=[settings.JWT_ALGORITHM])
            except JWTError:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"error": "UNAUTHORIZED", "message": "Invalid or expired token."},
                )

        if await redis.is_token_blacklisted(payload.get("jti", "")):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": "UNAUTHORIZED", "message": "Token revoked."},
            )
        request.state.user_id = payload.get("sub")
        request.state.user_role = payload.get("role")
        request.state.user_email = payload.get("email")

    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
    response.headers["X-Gateway"] = "shopwave-gateway"
    return response


@app.get("/health", include_in_schema=False)
async def health(request: Request) -> dict:
    redis_h = await request.app.state.redis.health_check()
    return {"service": settings.SERVICE_NAME, "status": "healthy", "dependencies": {"redis": redis_h}}


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def proxy(request: Request, path: str) -> Response:
    full_path = f"/{path}"
    upstream = _resolve_upstream(full_path)
    if not upstream:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"error": "NOT_FOUND", "message": f"No route for {full_path}"},
        )

    url = f"{upstream}{full_path}"
    if request.url.query:
        url += f"?{request.url.query}"

    headers = dict(request.headers)
    headers.pop("host", None)
    if hasattr(request.state, "user_id") and request.state.user_id:
        headers["X-User-ID"] = request.state.user_id
        headers["X-User-Role"] = getattr(request.state, "user_role", "")
        headers["X-User-Email"] = getattr(request.state, "user_email", "")

    body = await request.body()
    http: httpx.AsyncClient = request.app.state.http

    try:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=0.5, max=5),
            reraise=True,
        ):
            with attempt:
                upstream_response = await http.request(
                    method=request.method,
                    url=url,
                    headers=headers,
                    content=body,
                )

        return Response(
            content=upstream_response.content,
            status_code=upstream_response.status_code,
            headers=dict(upstream_response.headers),
            media_type=upstream_response.headers.get("content-type"),
        )
    except httpx.ConnectError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"error": "SERVICE_UNAVAILABLE", "message": "Upstream service unreachable."},
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Proxy error", extra={"path": full_path, "error": str(exc)})
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"error": "BAD_GATEWAY", "message": "Upstream service error."},
        )


@app.exception_handler(ShopWaveException)
async def _exc(r: Request, e: ShopWaveException) -> JSONResponse:
    return JSONResponse(status_code=e.status_code, content=e.to_dict())


instrument_app(app)
