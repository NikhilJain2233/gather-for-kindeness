"""Structured JSON logging with sensitive data redaction for CloudWatch."""

import contextvars
import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

request_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)

REDACTED_FIELDS = frozenset(
    {
        "password",
        "new_password",
        "old_password",
        "access_token",
        "refresh_token",
        "id_token",
        "token",
        "authorization",
        "secret",
        "client_secret",
        "secret_hash",
        "confirmation_code",
    }
)


def redact_sensitive(data: Any) -> Any:
    """Recursively mask sensitive keys before emitting structured logs."""
    if isinstance(data, dict):
        sanitized: dict[str, Any] = {}
        for key, value in data.items():
            if str(key).lower() in REDACTED_FIELDS:
                sanitized[key] = "***REDACTED***"
            else:
                sanitized[key] = redact_sensitive(value)
        return sanitized
    if isinstance(data, list):
        return [redact_sensitive(item) for item in data]
    return data


class JsonFormatter(logging.Formatter):
    """Formats Python log records as single-line JSON for CloudWatch Logs."""

    def __init__(self, service_name: str, environment: str) -> None:
        super().__init__()
        self.service_name = service_name
        self.environment = environment

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "service": self.service_name,
            "environment": self.environment,
            "message": record.getMessage(),
        }

        req_id = request_id_ctx.get()
        if req_id:
            payload["request_id"] = req_id

        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload["context"] = redact_sensitive(extra_fields)

        if record.exc_info and record.exc_info[0] is not None:
            payload["exception_type"] = record.exc_info[0].__name__
            # Only include full traceback in structured server logs, never in HTTP responses
            payload["traceback"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


def configure_logging(
    level: str = "INFO",
    service_name: str = "blanket-run-api",
    environment: str = "local",
) -> None:
    """Configure root logger for structured JSON output."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service_name=service_name, environment=environment))

    root_logger.handlers.clear()
    root_logger.addHandler(handler)

    # Keep noisy third-party loggers reasonable
    logging.getLogger("botocore").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Retrieve a named logger."""
    return logging.getLogger(name)

