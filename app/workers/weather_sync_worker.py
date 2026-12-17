"""Scheduled EventBridge Lambda worker syncing winter night temperatures."""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.schemas.dispatch import WeatherSyncRequest
from app.services.dispatch_service import DispatchService

logger = get_logger(__name__)


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Run periodic Open-Meteo sync to escalate CRITICAL cold-wave shelter needs."""
    settings = get_settings()
    configure_logging(
        level=settings.log_level,
        service_name=f"{settings.app_name}-weather-sync",
        environment=settings.environment,
    )

    simulate = bool(event.get("simulate_cold_wave", False))
    result = DispatchService(settings).sync_weather_priority(
        WeatherSyncRequest(simulate_cold_wave=simulate)
    )
    logger.info(
        "Scheduled weather sync finished",
        extra={
            "extra_fields": {
                "updated_count": result.updated_count,
                "critical_count": len(result.critical_need_ids),
                "source": result.source,
            }
        },
    )
    return {
        "updated_count": result.updated_count,
        "critical_need_ids": result.critical_need_ids,
        "source": result.source,
    }
