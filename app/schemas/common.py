"""Shared API response envelopes and error schemas."""

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Structured error object returned by exception handlers."""

    code: str = Field(..., examples=["RESOURCE_NOT_FOUND"])
    message: str = Field(..., examples=["Requested resource was not found."])
    request_id: str | None = Field(default=None)
    details: object | None = Field(default=None)


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    success: bool = False
    error: ErrorDetail


class PaginationMeta(BaseModel):
    """Cursor pagination metadata for list endpoints."""

    limit: int
    has_more: bool
    next_cursor: str | None = None


class APIResponse[T](BaseModel):
    """Consistent success envelope for API responses."""

    success: bool = True
    data: T
    message: str | None = None
    request_id: str | None = None
    pagination: PaginationMeta | None = None

