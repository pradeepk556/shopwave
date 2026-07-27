"""Base exception hierarchy for all ShopWave services."""
from __future__ import annotations

from typing import Any, Optional


class ShopWaveException(Exception):
    """Base exception for all ShopWave domain errors."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"
    message: str = "An unexpected error occurred."

    def __init__(
        self,
        message: Optional[str] = None,
        error_code: Optional[str] = None,
        details: Optional[Any] = None,
    ) -> None:
        self.message = message or self.__class__.message
        self.error_code = error_code or self.__class__.error_code
        self.details = details
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "error": self.error_code,
            "message": self.message,
        }
        if self.details is not None:
            result["details"] = self.details
        return result


class NotFoundError(ShopWaveException):
    status_code = 404
    error_code = "NOT_FOUND"
    message = "Resource not found."


class UnauthorizedError(ShopWaveException):
    status_code = 401
    error_code = "UNAUTHORIZED"
    message = "Authentication required."


class ForbiddenError(ShopWaveException):
    status_code = 403
    error_code = "FORBIDDEN"
    message = "You do not have permission to perform this action."


class ConflictError(ShopWaveException):
    status_code = 409
    error_code = "CONFLICT"
    message = "Resource already exists or is in a conflicting state."


class ValidationError(ShopWaveException):
    status_code = 422
    error_code = "VALIDATION_ERROR"
    message = "Input validation failed."


class ExternalServiceError(ShopWaveException):
    status_code = 502
    error_code = "EXTERNAL_SERVICE_ERROR"
    message = "An upstream service returned an error."


class RateLimitError(ShopWaveException):
    status_code = 429
    error_code = "RATE_LIMIT_EXCEEDED"
    message = "Too many requests. Please slow down."


class IdempotencyError(ShopWaveException):
    status_code = 409
    error_code = "IDEMPOTENCY_CONFLICT"
    message = "A request with this idempotency key already exists."


class SagaCompensationError(ShopWaveException):
    status_code = 500
    error_code = "SAGA_COMPENSATION_FAILED"
    message = "Distributed transaction compensation failed."


class CircuitBreakerOpenError(ShopWaveException):
    status_code = 503
    error_code = "CIRCUIT_BREAKER_OPEN"
    message = "Service is temporarily unavailable (circuit breaker open)."


class DatabaseError(ShopWaveException):
    status_code = 500
    error_code = "DATABASE_ERROR"
    message = "A database error occurred."


class MessageBrokerError(ShopWaveException):
    status_code = 500
    error_code = "MESSAGE_BROKER_ERROR"
    message = "Failed to publish or consume message from broker."
