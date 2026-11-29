"""Domain exceptions mapped to HTTP responses by the central error handlers."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for all errors that are safe to show to API clients."""

    status_code = 500
    code = "internal_error"
    default_message = "Internal server error"

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details = details
        self.headers = headers or {}
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    default_message = "Resource not found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    default_message = "Resource already exists"


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_failed"
    default_message = "Could not validate credentials"

    def __init__(self, message: str | None = None, **kwargs: Any) -> None:
        kwargs.setdefault("headers", {"WWW-Authenticate": "Bearer"})
        super().__init__(message, **kwargs)


class PermissionDeniedError(AppError):
    status_code = 403
    code = "forbidden"
    default_message = "You do not have permission to perform this action"


class DomainValidationError(AppError):
    status_code = 422
    code = "validation_error"
    default_message = "Request validation failed"

    @classmethod
    def for_field(cls, field: str, message: str) -> DomainValidationError:
        return cls(message, details=[{"field": field, "message": message}])


class RateLimitExceededError(AppError):
    status_code = 429
    code = "rate_limited"
    default_message = "Too many requests. Please try again later."

    def __init__(self, retry_after: int = 60) -> None:
        super().__init__(headers={"Retry-After": str(retry_after)})
        self.retry_after = retry_after
