"""Centralized FastAPI exception handlers ensuring safe, consistent error payloads."""

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import AppError
from app.core.logging import get_logger, request_id_ctx

logger = get_logger(__name__)


def _build_error_body(
    *,
    code: str,
    message: str,
    details: object | None = None,
) -> dict[str, object]:
    error_obj: dict[str, object] = {
        "code": code,
        "message": message,
        "request_id": request_id_ctx.get(),
    }
    if details is not None:
        error_obj["details"] = details
    return {
        "success": False,
        "error": error_obj,
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers to the FastAPI instance."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        log_fn = logger.warning if exc.status_code < 500 else logger.error
        log_fn(
            "Application error handled",
            extra={
                "extra_fields": {
                    "path": request.url.path,
                    "method": request.method,
                    "status_code": exc.status_code,
                    "error_code": exc.error_code,
                    "message": exc.message,
                }
            },
        )
        headers = (
            {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_build_error_body(
                code=exc.error_code,
                message=exc.message,
                details=exc.details,
            ),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_errors = [
            {
                "field": ".".join(str(part) for part in err.get("loc", [])),
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "validation_error"),
            }
            for err in exc.errors()
        ]
        logger.info(
            "Request validation failed",
            extra={
                "extra_fields": {
                    "path": request.url.path,
                    "method": request.method,
                    "error_count": len(sanitized_errors),
                }
            },
        )
        return JSONResponse(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            content=_build_error_body(
                code="VALIDATION_ERROR",
                message="Request validation failed.",
                details=sanitized_errors,
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        code_map = {
            400: "BAD_REQUEST",
            401: "AUTHENTICATION_REQUIRED",
            403: "INSUFFICIENT_PERMISSIONS",
            404: "RESOURCE_NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "RESOURCE_CONFLICT",
            422: "VALIDATION_ERROR",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content=_build_error_body(
                code=code_map.get(exc.status_code, "HTTP_ERROR"),
                message=str(exc.detail) if exc.detail else "Request failed.",
            ),
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(
        request: Request, exc: Exception
    ) -> JSONResponse:
        # Log full stack trace internally to CloudWatch, never expose to client
        logger.exception(
            "Unhandled server exception",
            extra={
                "extra_fields": {
                    "path": request.url.path,
                    "method": request.method,
                    "exception_type": type(exc).__name__,
                }
            },
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_build_error_body(
                code="INTERNAL_ERROR",
                message="An unexpected internal error occurred.",
            ),
        )

