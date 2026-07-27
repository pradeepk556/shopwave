"""ShopWave Shared Library — Common utilities for all microservices."""
from shopwave_shared.events import schemas as event_schemas
from shopwave_shared.exceptions.base import (
    ConflictError,
    ExternalServiceError,
    ForbiddenError,
    NotFoundError,
    ShopWaveException,
    UnauthorizedError,
    ValidationError,
)

__all__ = [
    "ConflictError",
    "ExternalServiceError",
    "ForbiddenError",
    "NotFoundError",
    "ShopWaveException",
    "UnauthorizedError",
    "ValidationError",
    "event_schemas",
]
