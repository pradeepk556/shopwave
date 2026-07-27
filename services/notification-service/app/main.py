"""Notification Service — WebSocket hub, Kafka consumer, async email dispatch."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from shopwave_shared.events.schemas import KafkaTopics
from shopwave_shared.exceptions.base import ShopWaveException
from shopwave_shared.kafka.consumer import BaseKafkaConsumer
from shopwave_shared.middleware.logging import configure_logging
from shopwave_shared.redis.client import RedisClient
from shopwave_shared.tracing.setup import instrument_app, setup_tracing

logger = logging.getLogger(__name__)


class NotificationSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    SERVICE_NAME: str = "notification-service"
    ENVIRONMENT: str = "production"
    LOG_LEVEL: str = "INFO"
    REDIS_URL: str = "redis://:redis_secret_2024@redis:6379/0"
    KAFKA_BOOTSTRAP_SERVERS: str = "kafka:9092"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://otel-collector:4317"
    ALLOWED_ORIGINS: str | list[str] = ["http://localhost:3000"]
    EMAIL_FROM: str = "noreply@shopwave.com"

    @field_validator("ALLOWED_ORIGINS", mode="after")
    @classmethod
    def parse_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v




settings = NotificationSettings()
configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL, settings.ENVIRONMENT)


class NotificationHub:
    """In-process WebSocket fan-out. Scale horizontally via Redis pub/sub."""

    def __init__(self) -> None:
        self._conns: dict[str, list[WebSocket]] = {}

    async def connect(self, user_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._conns.setdefault(user_id, []).append(ws)

    def disconnect(self, user_id: str, ws: WebSocket) -> None:
        if user_id in self._conns and ws in self._conns[user_id]:
            self._conns[user_id].remove(ws)

    async def send(self, user_id: str, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in self._conns.get(user_id, []):
            try:
                await ws.send_json(payload)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.disconnect(user_id, ws)


hub = NotificationHub()

NOTIFICATION_MAP: dict[str, tuple[str, str]] = {
    "order.created":     ("Order Received 🛒",    "Your order has been placed successfully!"),
    "order.confirmed":   ("Order Confirmed ✅",    "Your order is confirmed and being prepared."),
    "order.shipped":     ("Order Shipped 🚚",      "Your order is on the way!"),
    "order.delivered":   ("Order Delivered 📦",    "Your order has arrived. Enjoy!"),
    "order.cancelled":   ("Order Cancelled ❌",    "Your order has been cancelled."),
    "payment.processed": ("Payment Successful 💳", "Your payment was processed successfully."),
    "payment.failed":    ("Payment Failed ⚠️",     "We couldn't process your payment. Please retry."),
    "user.registered":   ("Welcome to ShopWave! 🎉", "Your account is ready. Happy shopping!"),
}


async def _send_email_mock(to: str, subject: str, body: str) -> None:
    await asyncio.sleep(0.05)
    logger.info("Email dispatched (mock)", extra={"to": to, "subject": subject})


class NotificationConsumer(BaseKafkaConsumer):
    def __init__(self, servers: str) -> None:
        super().__init__(
            servers,
            [KafkaTopics.ORDER_EVENTS, KafkaTopics.PAYMENT_EVENTS,
             KafkaTopics.USER_EVENTS, KafkaTopics.NOTIFICATION_EVENTS],
            "notification-service-consumer",
        )

    async def handle_message(self, topic: str, payload: dict[str, Any], headers: dict[str, str]) -> None:
        ev = payload.get("event_type", "")
        user_id = payload.get("user_id")
        if not user_id:
            return

        subject, message = NOTIFICATION_MAP.get(ev, ("Update", "You have a new update."))

        # Real-time WebSocket push
        await hub.send(user_id, {
            "type": "NOTIFICATION",
            "event_type": ev,
            "subject": subject,
            "message": message,
        })

        # Async email
        email = payload.get("email", f"{user_id}@shopwave.com")
        asyncio.create_task(_send_email_mock(email, subject, message))
        logger.info("Notification dispatched", extra={"event_type": ev, "user_id": user_id})


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    setup_tracing(settings.SERVICE_NAME, settings.OTEL_EXPORTER_OTLP_ENDPOINT, settings.ENVIRONMENT)
    redis = RedisClient(url=settings.REDIS_URL)
    app.state.redis = redis
    consumer = NotificationConsumer(settings.KAFKA_BOOTSTRAP_SERVERS)
    await consumer.start()
    task = asyncio.create_task(consumer.run())
    logger.info("Notification Service started")
    yield
    task.cancel()
    await consumer.stop()
    await redis.close()
    logger.info("Notification Service shutdown")


app = FastAPI(title="ShopWave Notification Service", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.ALLOWED_ORIGINS,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.websocket("/ws/notifications/{user_id}")
async def notification_ws(websocket: WebSocket, user_id: str) -> None:
    await hub.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(user_id, websocket)


@app.get("/health", include_in_schema=False)
async def health() -> dict:
    return {"service": settings.SERVICE_NAME, "status": "healthy"}


@app.exception_handler(ShopWaveException)
async def _exc(r: Request, e: ShopWaveException) -> JSONResponse:
    return JSONResponse(status_code=e.status_code, content=e.to_dict())


instrument_app(app)
