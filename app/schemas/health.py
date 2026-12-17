"""Health check response schema."""

from datetime import datetime

from pydantic import BaseModel


class HealthStatus(BaseModel):
    """Non-sensitive application health payload."""

    status: str
    service: str
    version: str
    environment: str
    timestamp: datetime

