"""Auth Service — FastAPI application factory with lifespan management."""
from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from app.api.v1.endpoints.auth import router as auth_router
from app.core.config import get_settings
from app.core.database import engine
from app.models.user import Base
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from shopwave_shared.exceptions.base import ShopWaveException
from shopwave_shared.middleware.logging import configure_logging
from shopwave_shared.redis.client import RedisClient
from shopwave_shared.tracing.setup import instrument_app, setup_tracing

settings = get_settings()
configure_logging(settings.SERVICE_NAME, settings.LOG_LEVEL, settings.ENVIRONMENT)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage startup and graceful shutdown."""
    logger.info("Starting Auth Service", extra={"env": settings.ENVIRONMENT})

    # Setup OTel tracing
    setup_tracing(
        service_name=settings.SERVICE_NAME,
        otlp_endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT,
        environment=settings.ENVIRONMENT,
    )

    # Run DB migrations (create tables if not exist — Alembic handles proper migrations)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Redis connection
    redis = RedisClient(url=settings.REDIS_URL, max_connections=settings.REDIS_MAX_CONNECTIONS)
    if not await redis.ping():
        logger.warning("Redis ping failed — service degraded")
    app.state.redis = redis

    # Seed default roles
    await _seed_roles()

    logger.info("Auth Service startup complete")
    yield

    # Graceful shutdown
    logger.info("Shutting down Auth Service")
    await redis.close()
    await engine.dispose()
    logger.info("Auth Service shutdown complete")


async def _seed_roles() -> None:
    """Ensure default roles exist in DB."""
    from app.core.database import AsyncSessionLocal
    from app.repositories.user_repository import UserRepository
    async with AsyncSessionLocal() as session:
        repo = UserRepository(session)
        for name, desc in [
            ("admin", "Platform administrator with full access"),
            ("vendor", "Vendor who can manage products and view orders"),
            ("customer", "Standard customer account"),
        ]:
            await repo.get_or_create_role(name, desc)  # type: ignore[call-arg]
        await session.commit()


def create_app() -> FastAPI:
    app = FastAPI(
        title="ShopWave Auth Service",
        description="JWT authentication, RBAC, and session management for ShopWave.",
        version="1.0.0",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # ── CORS ────────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Prometheus metrics ──────────────────────────────────────────────────
    Instrumentator(
        should_group_status_codes=True,
        should_ignore_untemplated=True,
        should_respect_env_var=True,
        should_instrument_requests_inprogress=True,
    ).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

    # ── Routes ──────────────────────────────────────────────────────────────
    app.include_router(auth_router)

    # ── Global exception handlers ───────────────────────────────────────────
    @app.exception_handler(ShopWaveException)
    async def shopwave_exception_handler(request: Request, exc: ShopWaveException) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception", extra={"path": request.url.path})
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": "INTERNAL_ERROR", "message": "An unexpected error occurred."},
        )

    # ── Health check ────────────────────────────────────────────────────────
    @app.get("/health", include_in_schema=False)
    async def health(request: Request) -> dict:
        redis_health = await request.app.state.redis.health_check()
        return {
            "service": settings.SERVICE_NAME,
            "status": "healthy" if redis_health["status"] == "healthy" else "degraded",
            "version": "1.0.0",
            "dependencies": {"redis": redis_health},
        }

    instrument_app(app)
    return app


app = create_app()
