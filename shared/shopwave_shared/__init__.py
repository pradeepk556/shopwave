"""ShopWave Shared Library — Common utilities for all microservices."""
from shopwave_shared.events import schemas as event_schemas
from shopwave_shared.exceptions.base import (
    ShopWaveException,
    NotFoundError,
    UnauthorizedError,
    ForbiddenError,
    ConflictError,
    ValidationError,
    ExternalServiceError,
)

__all__ = [
    "event_schemas",
    "ShopWaveException",
    "NotFoundError",
    "UnauthorizedError",
    "ForbiddenError",
    "ConflictError",
    "ValidationError",
    "ExternalServiceError",
]
