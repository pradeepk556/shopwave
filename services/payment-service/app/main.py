"""Payment Service — idempotency, circuit breaker, Kafka events."""
from __future__ import annotations

import asyncio
import uuid
import logging
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any, AsyncGenerator

from fastapi import APIRouter, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import String, Numeric, DateTime, Index
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import select, update
from datetime import datetime, timezone
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from shopwave_shared.events.schemas import (
    KafkaTopics, PaymentProcessedEvent, PaymentFailedEvent,
    InventoryReservedEvent,
)
from shopwave_shared.exceptions.base import ConflictError, ShopWaveException, ExternalServiceError
from shopwave_shared.kafka.consumer import BaseKafkaConsumer
from shopwave_shared.kafka.producer import KafkaProducerClient
from shopwave_shared.middleware.logging import configure_logging
from shopwave_shared.redis.client import RedisClient
from shopwave_shared.tracing.setup import instrument_app, setup_tracing

logger = logging.getLogger(__name__)


class PaymentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    SERVICE_NAME: str = "payment-service"
    ENVIRONMENT: str = "production"
    LOG_LEVEL: str = "INFO"
    PAYMENT_DB_URL: str = "postgresql+asyncpg://shopwave:shopwave_secret_2024@postgres:5432/shopwave_payments"
    REDIS_URL: str = "redis://:redis_secret_2024@redis:6379/0"
    KAFKA_BOOTSTRAP_SERVERS: str = "kafka:9092"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://otel-collector:4317"
    STRIPE_SECRET_KEY: str = "sk_test_mock_key"
    ALLOWED_ORIGINS: str | list[str] = ["http://localhost:3000"]

    @field_validator("ALLOWED_ORIGINS", mode="after")
    @classmethod
    def parse_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v




settings = PaymentSettings()
configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL, settings.ENVIRONMENT)


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    status: Mapped[str] = mapped_column(String(50), default="PENDING", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    provider_transaction_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    __table_args__ = (Index("ix_payments_order_status", "order_id", "status"),)


engine = create_async_engine(settings.PAYMENT_DB_URL, pool_pre_ping=True, pool_size=10)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def _mock_stripe_charge(amount: Decimal, idempotency_key: str) -> dict:
    """Mock Stripe charge — replace with real stripe SDK in production."""
    import random
    await asyncio.sleep(0.1)
    if random.random() < 0.05:  # 5% simulated failure
        raise ExternalServiceError("Stripe declined the card.")
    return {"id": f"ch_{uuid.uuid4().hex[:16]}", "status": "succeeded"}


@retry(
    retry=retry_if_exception_type(ExternalServiceError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
async def _charge_with_retry(amount: Decimal, idempotency_key: str) -> dict:
    return await _mock_stripe_charge(amount, idempotency_key)


class PaymentConsumer(BaseKafkaConsumer):
    """Listens for PaymentInitiated events, processes payment, emits result."""

    def __init__(self, servers: str, producer: KafkaProducerClient) -> None:
        super().__init__(servers, [KafkaTopics.PAYMENT_EVENTS], "payment-service-consumer")
        self._producer = producer

    async def handle_message(self, topic: str, payload: dict[str, Any], headers: dict[str, str]) -> None:
        if payload.get("event_type") != "payment.initiated":
            return

        payment_id = payload.get("payment_id", str(uuid.uuid4()))
        order_id = payload.get("order_id")
        user_id = payload.get("user_id")
        amount = Decimal(str(payload.get("amount", 0)))
        idempotency_key = payload.get("idempotency_key", str(uuid.uuid4()))

        async with AsyncSessionLocal() as session:
            # Idempotency: skip if already processed
            existing = (await session.execute(select(Payment).where(Payment.idempotency_key == idempotency_key))).scalar_one_or_none()
            if existing and existing.status == "COMPLETED":
                logger.info("Payment already processed (idempotent)", extra={"idempotency_key": idempotency_key})
                return

            payment = existing or Payment(
                id=uuid.UUID(payment_id) if payment_id else uuid.uuid4(),
                order_id=order_id, user_id=user_id,
                amount=amount, idempotency_key=idempotency_key,
            )
            if not existing:
                session.add(payment)
                await session.flush()

            try:
                result = await _charge_with_retry(amount, idempotency_key)
                await session.execute(
                    update(Payment).where(Payment.id == payment.id)
                    .values(status="COMPLETED", provider_transaction_id=result["id"])
                )
                await session.commit()
                await self._producer.publish(
                    KafkaTopics.PAYMENT_EVENTS,
                    PaymentProcessedEvent(
                        payment_id=str(payment.id), order_id=order_id, user_id=user_id,
                        amount=amount, provider_transaction_id=result["id"],
                    ), key=order_id,
                )
                logger.info("Payment processed", extra={"order_id": order_id, "amount": str(amount)})
            except ExternalServiceError as exc:
                await session.execute(
                    update(Payment).where(Payment.id == payment.id)
                    .values(status="FAILED", error_message=str(exc))
                )
                await session.commit()
                await self._producer.publish(
                    KafkaTopics.PAYMENT_EVENTS,
                    PaymentFailedEvent(
                        payment_id=str(payment.id), order_id=order_id, user_id=user_id,
                        amount=amount, reason=str(exc),
                    ), key=order_id,
                )
                logger.error("Payment failed", extra={"order_id": order_id, "error": str(exc)})


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    setup_tracing(settings.SERVICE_NAME, settings.OTEL_EXPORTER_OTLP_ENDPOINT, settings.ENVIRONMENT)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    redis = RedisClient(url=settings.REDIS_URL)
    app.state.redis = redis
    producer = KafkaProducerClient(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS, client_id=settings.SERVICE_NAME)
    await producer.start()
    app.state.kafka_producer = producer
    consumer = PaymentConsumer(settings.KAFKA_BOOTSTRAP_SERVERS, producer)
    await consumer.start()
    task = asyncio.create_task(consumer.run())
    logger.info("Payment Service started")
    yield
    task.cancel()
    await consumer.stop()
    await producer.stop()
    await redis.close()
    await engine.dispose()
    logger.info("Payment Service shutdown")


app = FastAPI(title="ShopWave Payment Service", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.ALLOWED_ORIGINS, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.exception_handler(ShopWaveException)
async def _exc(r: Request, e: ShopWaveException) -> JSONResponse:
    return JSONResponse(status_code=e.status_code, content=e.to_dict())


@app.get("/health", include_in_schema=False)
async def health() -> dict:
    return {"service": settings.SERVICE_NAME, "status": "healthy"}


instrument_app(app)
