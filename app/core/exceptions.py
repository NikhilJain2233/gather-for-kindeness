"""Consistent application exception hierarchy mapped to HTTP status codes."""

from typing import Any


class AppError(Exception):
    """Base application error returned through centralized exception handlers."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"
    default_message: str = "An unexpected internal error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        error_code: str | None = None,
        details: Any | None = None,
    ) -> None:
        self.message = message or self.default_message
        if error_code is not None:
            self.error_code = error_code
        self.details = details
        super().__init__(self.message)


class BadRequestError(AppError):
    status_code = 400
    error_code = "BAD_REQUEST"
    default_message = "Invalid request."


class AuthenticationError(AppError):
    status_code = 401
    error_code = "AUTHENTICATION_REQUIRED"
    default_message = "Authentication required."


class ForbiddenError(AppError):
    status_code = 403
    error_code = "INSUFFICIENT_PERMISSIONS"
    default_message = "Insufficient permissions to perform this action."


class NotFoundError(AppError):
    status_code = 404
    error_code = "RESOURCE_NOT_FOUND"
    default_message = "Requested resource was not found."


class ConflictError(AppError):
    status_code = 409
    error_code = "RESOURCE_CONFLICT"
    default_message = "Resource already exists or conflicts with current state."


class ValidationAppError(AppError):
    status_code = 422
    error_code = "VALIDATION_ERROR"
    default_message = "Request validation failed."


class ExternalServiceError(AppError):
    status_code = 502
    error_code = "UPSTREAM_SERVICE_ERROR"
    default_message = "An upstream service request failed."


class ServiceUnavailableError(AppError):
    status_code = 503
    error_code = "SERVICE_TEMPORARILY_UNAVAILABLE"
    default_message = "Service is temporarily unavailable. Please retry shortly."

