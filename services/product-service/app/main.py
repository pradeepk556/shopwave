"""Product Service — catalog CRUD, CQRS read model via Redis, inventory Saga."""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from shopwave_shared.events.schemas import (
    InventoryReservationFailedEvent,
    InventoryReservedEvent,
    KafkaTopics,
)
from shopwave_shared.exceptions.base import NotFoundError, ShopWaveException
from shopwave_shared.kafka.consumer import BaseKafkaConsumer
from shopwave_shared.kafka.producer import KafkaProducerClient
from shopwave_shared.middleware.logging import configure_logging
from shopwave_shared.redis.client import RedisClient
from shopwave_shared.tracing.setup import instrument_app, setup_tracing
from sqlalchemy import (
    Boolean,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

logger = logging.getLogger(__name__)
CACHE_TTL = 300


class ProductSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    SERVICE_NAME: str = "product-service"
    ENVIRONMENT: str = "production"
    LOG_LEVEL: str = "INFO"
    PRODUCT_DB_URL: str = "postgresql+asyncpg://shopwave:shopwave_secret_2024@postgres:5432/shopwave_products"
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




settings = ProductSettings()
configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL, settings.ENVIRONMENT)


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    category: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    vendor_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    __table_args__ = (
        Index("ix_products_category_active", "category", "is_active"),
        Index("ix_products_price", "price"),
    )


engine = create_async_engine(settings.PRODUCT_DB_URL, pool_pre_ping=True, pool_size=10)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


class CreateProductRequest(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    description: str | None = None
    price: Decimal = Field(gt=0)
    stock: int = Field(ge=0)
    category: str | None = None
    image_url: str | None = None


class UpdateProductRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    price: Decimal | None = Field(None, gt=0)
    stock: int | None = Field(None, ge=0)
    category: str | None = None
    is_active: bool | None = None


class ProductResponse(BaseModel):
    id: uuid.UUID; name: str; description: str | None; price: Decimal
    stock: int; category: str | None; vendor_id: str; is_active: bool
    image_url: str | None; created_at: datetime; updated_at: datetime
    model_config = {"from_attributes": True}


class PaginatedProducts(BaseModel):
    items: list[ProductResponse]; total: int; page: int; page_size: int; pages: int


class InventoryConsumer(BaseKafkaConsumer):
    """Listens for order.created → reserves inventory → emits result."""

    def __init__(self, servers: str, producer: KafkaProducerClient) -> None:
        super().__init__(servers, [KafkaTopics.ORDER_EVENTS], "product-inventory-consumer")
        self._producer = producer

    async def handle_message(self, topic: str, payload: dict[str, Any], headers: dict[str, str]) -> None:
        if payload.get("event_type") != "order.created":
            return
        order_id = payload.get("order_id")
        items = payload.get("items", [])
        reservation_id = str(uuid.uuid4())

        async with AsyncSessionLocal() as session:
            failed: list[dict] = []
            for item in items:
                pid = item.get("product_id")
                qty = item.get("quantity", 0)
                p = (await session.execute(
                    select(Product).where(Product.id == pid, Product.is_active == True)
                )).scalar_one_or_none()
                if not p or p.stock < qty:
                    failed.append({"product_id": pid, "requested": qty, "available": p.stock if p else 0})

            if failed:
                await self._producer.publish(
                    KafkaTopics.INVENTORY_EVENTS,
                    InventoryReservationFailedEvent(
                        order_id=order_id, reason="Insufficient stock", failed_items=failed,
                    ), key=order_id,
                )
            else:
                for item in items:
                    await session.execute(
                        update(Product).where(Product.id == item["product_id"])
                        .values(stock=Product.stock - item["quantity"])
                    )
                await session.commit()
                await self._producer.publish(
                    KafkaTopics.INVENTORY_EVENTS,
                    InventoryReservedEvent(order_id=order_id, items=items, reservation_id=reservation_id),
                    key=order_id,
                )
                logger.info("Inventory reserved", extra={"order_id": order_id})


router = APIRouter(prefix="/api/v1/products", tags=["Products"])


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    body: CreateProductRequest, request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Any:
    vendor_id = getattr(request.state, "user_id", "system")
    product = Product(vendor_id=vendor_id, **body.model_dump())
    db.add(product)
    await db.commit()
    await db.refresh(product)
    await request.app.state.redis.invalidate_pattern("products:list:*")
    return product


@router.get("", response_model=PaginatedProducts)
async def list_products(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1), page_size: int = Query(20, le=100),
    category: str | None = None, q: str | None = None,
    min_price: float | None = None, max_price: float | None = None,
) -> Any:
    redis: RedisClient = request.app.state.redis
    cat_key = category.lower() if category else ""
    cache_key = f"products:list:{page}:{page_size}:{cat_key}:{q}:{min_price}:{max_price}"
    cached = await redis.get_json(cache_key)
    if cached:
        return cached

    query = select(Product).where(Product.is_active == True)
    if category:
        query = query.where(func.lower(Product.category) == category.lower())
    if q:
        query = query.where(Product.name.ilike(f"%{q}%"))
    if min_price is not None:
        query = query.where(Product.price >= min_price)
    if max_price is not None:
        query = query.where(Product.price <= max_price)

    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    products = (await db.execute(query.offset((page - 1) * page_size).limit(page_size))).scalars().all()

    result = PaginatedProducts(
        items=products, total=total, page=page, page_size=page_size,  # type: ignore[arg-type]
        pages=(total + page_size - 1) // page_size,
    )
    await redis.set_json(cache_key, result.model_dump(mode="json"), ttl=CACHE_TTL)
    return result


@router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: uuid.UUID, request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Any:
    redis: RedisClient = request.app.state.redis
    cache_key = f"products:{product_id}"
    cached = await redis.get_json(cache_key)
    if cached:
        return cached
    product = (await db.execute(
        select(Product).where(Product.id == product_id, Product.is_active == True)
    )).scalar_one_or_none()
    if not product:
        raise NotFoundError(f"Product {product_id} not found.")
    resp = ProductResponse.model_validate(product).model_dump(mode="json")
    await redis.set_json(cache_key, resp, ttl=CACHE_TTL)
    return resp


@router.patch("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: uuid.UUID, body: UpdateProductRequest,
    request: Request, db: Annotated[AsyncSession, Depends(get_db)],
) -> Any:
    product = (await db.execute(select(Product).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise NotFoundError(f"Product {product_id} not found.")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(product, k, v)
    await db.commit()
    await db.refresh(product)
    redis: RedisClient = request.app.state.redis
    await redis.delete(f"products:{product_id}")
    await redis.invalidate_pattern("products:list:*")
    return product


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
    consumer = InventoryConsumer(settings.KAFKA_BOOTSTRAP_SERVERS, producer)
    await consumer.start()
    task = asyncio.create_task(consumer.run())
    logger.info("Product Service started")
    yield
    task.cancel()
    await consumer.stop()
    await producer.stop()
    await redis.close()
    await engine.dispose()
    logger.info("Product Service shutdown")


app = FastAPI(title="ShopWave Product Service", version="1.0.0", lifespan=lifespan)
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
