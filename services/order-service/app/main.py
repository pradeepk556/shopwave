"""Order Service — Saga orchestration, WebSockets, Kafka, idempotency."""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Any

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from shopwave_shared.events.schemas import (
    KafkaTopics,
    OrderCreatedEvent,
    OrderItem,
    OrderStatus,
    PaymentInitiatedEvent,
)
from shopwave_shared.exceptions.base import (
    ConflictError,
    NotFoundError,
    ShopWaveException,
)
from shopwave_shared.kafka.consumer import BaseKafkaConsumer
from shopwave_shared.kafka.producer import KafkaProducerClient
from shopwave_shared.middleware.logging import configure_logging
from shopwave_shared.redis.client import RedisClient
from shopwave_shared.tracing.setup import instrument_app, setup_tracing
from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

logger = logging.getLogger(__name__)


class OrderSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    SERVICE_NAME: str = "order-service"
    ENVIRONMENT: str = "production"
    LOG_LEVEL: str = "INFO"
    ORDER_DB_URL: str = "postgresql+asyncpg://shopwave:shopwave_secret_2024@postgres:5432/shopwave_orders"
    REDIS_URL: str = "redis://:redis_secret_2024@redis:6379/0"
    KAFKA_BOOTSTRAP_SERVERS: str = "kafka:9092"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://otel-collector:4317"
    ALLOWED_ORIGINS: str | list[str] = ["http://localhost:3000"]

    @field_validator("ALLOWED_ORIGINS", mode="after")
    @classmethod
    def parse_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v




settings = OrderSettings()
configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL, settings.ENVIRONMENT)


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), default=OrderStatus.PENDING, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    shipping_address: Mapped[dict] = mapped_column(JSONB, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    saga_state: Mapped[str] = mapped_column(String(50), default="STARTED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    items: Mapped[list[OrderLineItem]] = relationship("OrderLineItem", back_populates="order", cascade="all, delete-orphan")
    __table_args__ = (Index("ix_orders_user_status", "user_id", "status"),)


class OrderLineItem(Base):
    __tablename__ = "order_line_items"
    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"))
    product_id: Mapped[str] = mapped_column(String(255), nullable=False)
    product_name: Mapped[str] = mapped_column(String(500), nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    total_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    order: Mapped[Order] = relationship("Order", back_populates="items")


engine = create_async_engine(settings.ORDER_DB_URL, pool_pre_ping=True, pool_size=10)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


class OrderItemReq(BaseModel):
    product_id: str
    product_name: str
    quantity: int = Field(gt=0)
    unit_price: Decimal = Field(gt=0)


class CreateOrderRequest(BaseModel):
    items: list[OrderItemReq] = Field(min_length=1)
    shipping_address: dict
    idempotency_key: str = Field(default_factory=lambda: str(uuid.uuid4()))


class OrderItemResp(BaseModel):
    product_id: str; product_name: str; quantity: int; unit_price: Decimal; total_price: Decimal
    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    id: uuid.UUID; user_id: uuid.UUID; status: str; total_amount: Decimal
    shipping_address: dict; saga_state: str; items: list[OrderItemResp]
    created_at: datetime; updated_at: datetime
    model_config = {"from_attributes": True}


class PaginatedOrders(BaseModel):
    items: list[OrderResponse]; total: int; page: int; page_size: int; pages: int


class WsManager:
    def __init__(self) -> None:
        self._conns: dict[str, list[WebSocket]] = {}

    async def connect(self, uid: str, ws: WebSocket) -> None:
        await ws.accept()
        self._conns.setdefault(uid, []).append(ws)

    def disconnect(self, uid: str, ws: WebSocket) -> None:
        if uid in self._conns and ws in self._conns[uid]:
            self._conns[uid].remove(ws)

    async def send(self, uid: str, msg: dict) -> None:
        for ws in self._conns.get(uid, []):
            try:
                await ws.send_json(msg)
            except Exception:  # noqa: BLE001, S110
                pass


ws_mgr = WsManager()


class SagaConsumer(BaseKafkaConsumer):
    def __init__(self, servers: str, producer: KafkaProducerClient) -> None:
        super().__init__(servers, [KafkaTopics.PAYMENT_EVENTS, KafkaTopics.INVENTORY_EVENTS], "order-saga")
        self._producer = producer

    async def handle_message(self, topic: str, payload: dict[str, Any], headers: dict[str, str]) -> None:
        ev = payload.get("event_type", "")
        oid = payload.get("order_id")
        uid = payload.get("user_id", "")
        async with AsyncSessionLocal() as s:
            if ev == "product.inventory_reserved":
                await s.execute(update(Order).where(Order.id == oid).values(saga_state="INVENTORY_RESERVED"))
                await s.commit()
                r = await s.execute(select(Order).where(Order.id == oid))
                o = r.scalar_one_or_none()
                if o:
                    await self._producer.publish(
                        KafkaTopics.PAYMENT_EVENTS,
                        PaymentInitiatedEvent(
                            payment_id=str(uuid.uuid4()), order_id=str(o.id),
                            user_id=str(o.user_id), amount=o.total_amount,
                            idempotency_key=o.idempotency_key,
                        ), key=str(o.id),
                    )
            elif ev == "payment.processed":
                await s.execute(update(Order).where(Order.id == oid).values(status=OrderStatus.CONFIRMED, saga_state="COMPLETED"))
                await s.commit()
                await ws_mgr.send(uid, {"type": "ORDER_CONFIRMED", "order_id": oid, "status": OrderStatus.CONFIRMED})
            elif ev in ("payment.failed", "product.inventory_reservation_failed"):
                await s.execute(update(Order).where(Order.id == oid).values(status=OrderStatus.CANCELLED, saga_state="COMPENSATED"))
                await s.commit()
                await ws_mgr.send(uid, {"type": "ORDER_CANCELLED", "order_id": oid, "reason": payload.get("reason", "")})


router = APIRouter(prefix="/api/v1/orders", tags=["Orders"])


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(body: CreateOrderRequest, request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Any:
    user_id = getattr(request.state, "user_id", "anonymous")
    existing = (await db.execute(select(Order).where(Order.idempotency_key == body.idempotency_key))).scalar_one_or_none()
    if existing:
        raise ConflictError("Order with this idempotency key already exists.")
    total = sum(i.unit_price * i.quantity for i in body.items)
    order = Order(user_id=uuid.UUID(user_id), total_amount=total, shipping_address=body.shipping_address, idempotency_key=body.idempotency_key)
    db.add(order)
    await db.flush()
    for i in body.items:
        db.add(OrderLineItem(order_id=order.id, product_id=i.product_id, product_name=i.product_name, quantity=i.quantity, unit_price=i.unit_price, total_price=i.unit_price * i.quantity))
    await db.commit()
    await db.refresh(order, ["items"])
    producer: KafkaProducerClient = request.app.state.kafka_producer
    await producer.publish(
        KafkaTopics.ORDER_EVENTS,
        OrderCreatedEvent(
            order_id=str(order.id), user_id=user_id,
            items=[OrderItem(product_id=i.product_id, product_name=i.product_name, quantity=i.quantity, unit_price=i.unit_price, total_price=i.total_price) for i in order.items],
            total_amount=order.total_amount, shipping_address=order.shipping_address, idempotency_key=order.idempotency_key,
        ), key=str(order.id),
    )
    return order


@router.get("", response_model=PaginatedOrders)
async def list_orders(request: Request, db: Annotated[AsyncSession, Depends(get_db)], page: int = Query(1, ge=1), page_size: int = Query(20, le=100)) -> Any:
    uid = uuid.UUID(getattr(request.state, "user_id", str(uuid.uuid4())))
    total = len((await db.execute(select(Order.id).where(Order.user_id == uid))).scalars().all())
    orders = (await db.execute(select(Order).where(Order.user_id == uid).offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return PaginatedOrders(items=orders, total=total, page=page, page_size=page_size, pages=(total + page_size - 1) // page_size)  # type: ignore[arg-type]


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(order_id: uuid.UUID, request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Any:
    uid = uuid.UUID(getattr(request.state, "user_id", str(uuid.uuid4())))
    order = (await db.execute(select(Order).where(Order.id == order_id, Order.user_id == uid))).scalar_one_or_none()
    if not order:
        raise NotFoundError(f"Order {order_id} not found.")
    return order


@router.websocket("/ws/{user_id}")
async def order_ws(websocket: WebSocket, user_id: str) -> None:
    await ws_mgr.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_mgr.disconnect(user_id, websocket)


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
    consumer = SagaConsumer(settings.KAFKA_BOOTSTRAP_SERVERS, producer)
    await consumer.start()
    task = asyncio.create_task(consumer.run())
    logger.info("Order Service started")
    yield
    task.cancel()
    await consumer.stop()
    await producer.stop()
    await redis.close()
    await engine.dispose()
    logger.info("Order Service shutdown")


app = FastAPI(title="ShopWave Order Service", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.ALLOWED_ORIGINS, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
app.include_router(router)


@app.exception_handler(ShopWaveException)
async def _exc(r: Request, e: ShopWaveException) -> JSONResponse:
    return JSONResponse(status_code=e.status_code, content=e.to_dict())


@app.get("/health", include_in_schema=False)
async def health() -> dict:
    return {"service": settings.SERVICE_NAME, "status": "healthy"}


instrument_app(app)
