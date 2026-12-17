"""Health check endpoint."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.logging import request_id_ctx
from app.schemas.common import APIResponse
from app.schemas.health import HealthStatus

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=APIResponse[HealthStatus],
    summary="Application health check",
)
async def health_check(
    settings: Settings = Depends(get_settings),
) -> APIResponse[HealthStatus]:
    """Return non-sensitive service health metadata."""
    data = HealthStatus(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.now(UTC),
    )
    return APIResponse(
        success=True,
        data=data,
        request_id=request_id_ctx.get(),
    )

