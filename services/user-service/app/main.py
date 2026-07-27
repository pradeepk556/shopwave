"""User Service — profile management, addresses, RBAC."""
from __future__ import annotations

import uuid
import logging
from contextlib import asynccontextmanager
from typing import Annotated, Any, AsyncGenerator, Optional

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, EmailStr, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import select, update
from datetime import datetime, timezone

from shopwave_shared.exceptions.base import ForbiddenError, NotFoundError, ShopWaveException
from shopwave_shared.middleware.logging import configure_logging
from shopwave_shared.tracing.setup import instrument_app, setup_tracing

logger = logging.getLogger(__name__)


class UserSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    SERVICE_NAME: str = "user-service"
    ENVIRONMENT: str = "production"
    LOG_LEVEL: str = "INFO"
    USER_DB_URL: str = "postgresql+asyncpg://shopwave:shopwave_secret_2024@postgres:5432/shopwave_users"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://otel-collector:4317"
    ALLOWED_ORIGINS: str | list[str] = ["http://localhost:3000"]

    @field_validator("ALLOWED_ORIGINS", mode="after")
    @classmethod
    def parse_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v




settings = UserSettings()
configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL, settings.ENVIRONMENT)


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserProfile(Base):
    __tablename__ = "user_profiles"
    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    first_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    preferences: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
    addresses: Mapped[list["Address"]] = relationship("Address", back_populates="profile", cascade="all, delete-orphan")


class Address(Base):
    __tablename__ = "addresses"
    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    profile_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("user_profiles.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(100), default="Home", nullable=False)
    street: Mapped[str] = mapped_column(String(500), nullable=False)
    city: Mapped[str] = mapped_column(String(200), nullable=False)
    state: Mapped[str] = mapped_column(String(200), nullable=False)
    zip_code: Mapped[str] = mapped_column(String(20), nullable=False)
    country: Mapped[str] = mapped_column(String(100), default="US", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    profile: Mapped["UserProfile"] = relationship("UserProfile", back_populates="addresses")


engine = create_async_engine(settings.USER_DB_URL, pool_pre_ping=True, pool_size=10)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


class UpdateProfileRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    preferences: Optional[dict] = None


class AddressRequest(BaseModel):
    label: str = "Home"
    street: str
    city: str
    state: str
    zip_code: str
    country: str = "US"
    is_default: bool = False


class AddressResponse(BaseModel):
    id: uuid.UUID; label: str; street: str; city: str; state: str
    zip_code: str; country: str; is_default: bool
    model_config = {"from_attributes": True}


class ProfileResponse(BaseModel):
    id: uuid.UUID; user_id: str; first_name: Optional[str]; last_name: Optional[str]
    phone: Optional[str]; avatar_url: Optional[str]; preferences: dict
    addresses: list[AddressResponse]; created_at: datetime; updated_at: datetime
    model_config = {"from_attributes": True}


router = APIRouter(prefix="/api/v1/users", tags=["Users"])


async def _get_or_create_profile(user_id: str, db: AsyncSession) -> UserProfile:
    p = (await db.execute(select(UserProfile).where(UserProfile.user_id == user_id))).scalar_one_or_none()
    if not p:
        p = UserProfile(user_id=user_id)
        db.add(p)
        await db.flush()
    return p


@router.get("/me", response_model=ProfileResponse)
async def get_my_profile(request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Any:
    user_id = getattr(request.state, "user_id", None) or request.headers.get("X-User-ID")
    profile = await _get_or_create_profile(user_id, db)
    await db.refresh(profile, ["addresses"])
    return profile


@router.patch("/me", response_model=ProfileResponse)
async def update_my_profile(body: UpdateProfileRequest, request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Any:
    user_id = getattr(request.state, "user_id", None) or request.headers.get("X-User-ID")
    profile = await _get_or_create_profile(user_id, db)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(profile, k, v)
    await db.commit()
    await db.refresh(profile, ["addresses"])
    return profile


@router.post("/me/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
async def add_address(body: AddressRequest, request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Any:
    user_id = getattr(request.state, "user_id", None) or request.headers.get("X-User-ID")
    profile = await _get_or_create_profile(user_id, db)
    if body.is_default:
        await db.execute(update(Address).where(Address.profile_id == profile.id).values(is_default=False))
    addr = Address(profile_id=profile.id, **body.model_dump())
    db.add(addr)
    await db.commit()
    await db.refresh(addr)
    return addr


@router.get("/{user_id}", response_model=ProfileResponse)
async def get_user_profile(user_id: str, request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Any:
    role = getattr(request.state, "user_role", None) or request.headers.get("X-User-Role", "")
    caller_id = getattr(request.state, "user_id", None) or request.headers.get("X-User-ID", "")
    if role not in ("admin",) and caller_id != user_id:
        raise ForbiddenError("Access denied.")
    profile = (await db.execute(select(UserProfile).where(UserProfile.user_id == user_id))).scalar_one_or_none()
    if not profile:
        raise NotFoundError(f"User {user_id} not found.")
    await db.refresh(profile, ["addresses"])
    return profile


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    setup_tracing(settings.SERVICE_NAME, settings.OTEL_EXPORTER_OTLP_ENDPOINT, settings.ENVIRONMENT)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("User Service started")
    yield
    await engine.dispose()
    logger.info("User Service shutdown")


app = FastAPI(title="ShopWave User Service", version="1.0.0", lifespan=lifespan)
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
