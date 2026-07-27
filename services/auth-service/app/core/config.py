"""Auth Service configuration using Pydantic Settings v2."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Service
    SERVICE_NAME: str = "auth-service"
    ENVIRONMENT: str = "production"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    PORT: int = 8001

    # Database
    AUTH_DB_URL: str = "postgresql+asyncpg://shopwave:shopwave_secret_2024@postgres:5432/shopwave_auth"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 3600

    # Redis
    REDIS_URL: str = "redis://:redis_secret_2024@redis:6379/0"
    REDIS_MAX_CONNECTIONS: int = 50

    # JWT
    JWT_ALGORITHM: str = "RS256"
    JWT_PRIVATE_KEY_PATH: str = "/run/secrets/jwt_private_key"
    JWT_PUBLIC_KEY_PATH: str = "/run/secrets/jwt_public_key"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # CORS
    ALLOWED_ORIGINS: str | list[str] = ["http://localhost:3000", "http://localhost:80"]

    # Kafka
    KAFKA_BOOTSTRAP_SERVERS: str = "kafka:9092"

    # OTel
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://otel-collector:4317"

    # Security
    BCRYPT_ROUNDS: int = 12
    MAX_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_DURATION_MINUTES: int = 15

    @field_validator("ALLOWED_ORIGINS", mode="after")
    @classmethod
    def parse_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v



@lru_cache
def get_settings() -> AuthSettings:
    return AuthSettings()
