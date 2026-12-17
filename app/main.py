"""FastAPI application entry point and factory."""

import uuid
from collections.abc import Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.error_handlers import register_exception_handlers
from app.core.logging import configure_logging, get_logger, request_id_ctx


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a Blanket Run FastAPI application instance."""
    cfg = settings or get_settings()

    configure_logging(
        level=cfg.log_level,
        service_name=cfg.app_name,
        environment=cfg.environment,
    )
    logger = get_logger(__name__)

    docs_url = "/docs" if cfg.is_docs_enabled else None
    redoc_url = "/redoc" if cfg.is_docs_enabled else None
    openapi_url = "/openapi.json" if cfg.is_docs_enabled else None

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="Blanket Run Serverless Backend API (Phase 1)",
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    # Restrict CORS explicitly; allow credentials only with explicit origins
    allow_credentials = "*" not in cfg.cors_origins
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @application.middleware("http")
    async def request_context_middleware(
        request: Request, call_next: Callable[[Request], Response]
    ) -> Response:
        aws_ctx = request.scope.get("aws.context")
        aws_req_id = getattr(aws_ctx, "aws_request_id", None) if aws_ctx else None
        req_id = (
            request.headers.get("X-Request-ID")
            or aws_req_id
            or str(uuid.uuid4())
        )
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(application)
    application.include_router(api_v1_router)

    logger.info(
        "FastAPI application initialized",
        extra={
            "extra_fields": {
                "environment": cfg.environment,
                "docs_enabled": cfg.is_docs_enabled,
            }
        },
    )
    return application


app = create_app()

