"""DynamoDB client factory, serialization helpers, pagination cursors, and error handling."""

from __future__ import annotations

import base64
import binascii
import json
import threading
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ExternalServiceError,
    ServiceUnavailableError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

_serializer = TypeSerializer()
_deserializer = TypeDeserializer()

_client_lock = threading.Lock()
_cached_clients: dict[tuple[str, str | None], tuple[Any, Any]] = {}
_cached_aws_clients: dict[tuple[str, str], Any] = {}

_THROTTLING_CODES = frozenset(
    {
        "ProvisionedThroughputExceededException",
        "ThrottlingException",
        "RequestLimitExceeded",
    }
)


@dataclass(frozen=True, slots=True)
class PaginatedResult:
    """Internal repository container for cursor-paginated DynamoDB query results."""

    items: list[dict[str, Any]]
    next_cursor: str | None = None


def get_dynamodb_clients(
    settings: Settings | None = None,
) -> tuple[Any, Any]:
    """Return cached (dynamodb_client, dynamodb_resource) for the current configuration."""
    cfg = settings or get_settings()
    cache_key = (cfg.aws_region, cfg.dynamodb_endpoint_url)
    with _client_lock:
        if cache_key not in _cached_clients:
            boto_cfg = Config(
                region_name=cfg.aws_region,
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=10,
            )
            kwargs: dict[str, Any] = {
                "region_name": cfg.aws_region,
                "config": boto_cfg,
            }
            if cfg.dynamodb_endpoint_url:
                kwargs["endpoint_url"] = cfg.dynamodb_endpoint_url
                # DynamoDB Local expects dummy credentials when none are in env
                local_markers = ("localhost", "127.0.0.1", "dynamodb-local")
                if any(m in cfg.dynamodb_endpoint_url for m in local_markers):
                    kwargs.setdefault("aws_access_key_id", "local")
                    kwargs.setdefault("aws_secret_access_key", "local")

            client = boto3.client("dynamodb", **kwargs)
            resource = boto3.resource("dynamodb", **kwargs)
            _cached_clients[cache_key] = (client, resource)
        return _cached_clients[cache_key]


def get_aws_service_client(service_name: str, settings: Settings | None = None) -> Any:
    """Return a cached thread-safe boto3 client for S3, SQS, or SNS."""
    cfg = settings or get_settings()
    cache_key = (service_name, cfg.aws_region)
    with _client_lock:
        if cache_key not in _cached_aws_clients:
            boto_cfg = Config(
                region_name=cfg.aws_region,
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=10,
            )
            _cached_aws_clients[cache_key] = boto3.client(
                service_name,
                region_name=cfg.aws_region,
                config=boto_cfg,
            )
        return _cached_aws_clients[cache_key]


def reset_dynamodb_clients() -> None:
    """Clear cached AWS/DynamoDB clients (primarily used in tests)."""
    with _client_lock:
        _cached_clients.clear()
        _cached_aws_clients.clear()


def normalize_dynamodb_value(value: Any) -> Any:
    """Convert Python floats into DynamoDB-safe Decimals recursively."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: normalize_dynamodb_value(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [normalize_dynamodb_value(v) for v in value]
    return value


def serialize_item(item: dict[str, Any]) -> dict[str, Any]:
    """Serialize a Python dict into DynamoDB low-level AttributeValue map."""
    normalized = normalize_dynamodb_value(item)
    return {k: _serializer.serialize(v) for k, v in normalized.items() if v is not None}


def serialize_value(value: Any) -> dict[str, Any]:
    """Serialize a single Python value into a DynamoDB AttributeValue."""
    return _serializer.serialize(normalize_dynamodb_value(value))


def deserialize_item(item: dict[str, Any]) -> dict[str, Any]:
    """Deserialize a DynamoDB low-level AttributeValue map into a Python dict."""
    return {k: _deserializer.deserialize(v) for k, v in item.items()}


def encode_cursor(last_evaluated_key: dict[str, Any] | None) -> str | None:
    """Encode a DynamoDB LastEvaluatedKey into an opaque URL-safe cursor string."""
    if not last_evaluated_key:
        return None
    raw = json.dumps(last_evaluated_key, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(
    cursor: str | None,
    *,
    required_keys: frozenset[str],
    expected_partition: tuple[str, str] | None = None,
) -> dict[str, Any] | None:
    """Decode and validate an opaque pagination cursor against expected key structure."""
    if cursor is None:
        return None
    cleaned = cursor.strip()
    if not cleaned:
        return None

    try:
        padded = cleaned + "=" * (-len(cleaned) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        payload = json.loads(decoded.decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc

    if not isinstance(payload, dict) or not required_keys.issubset(payload.keys()):
        raise BadRequestError("Invalid pagination cursor.")
    if not all(isinstance(v, str) and v for v in payload.values()):
        raise BadRequestError("Invalid pagination cursor.")
    if expected_partition is not None:
        pk_attr, pk_val = expected_partition
        if payload.get(pk_attr) != pk_val:
            raise BadRequestError("Pagination cursor does not match query scope.")

    return payload


def extract_transaction_cancellation_reasons(exc: ClientError) -> list[str]:
    """Return CancellationReasons codes from a TransactionCanceledException."""
    reasons = exc.response.get("CancellationReasons") or []
    return [str(r.get("Code", "None")) for r in reasons]


def is_conditional_check_failed(exc: ClientError) -> bool:
    """Return True if a boto3 ClientError represents a conditional write failure."""
    code = exc.response.get("Error", {}).get("Code", "")
    if code == "ConditionalCheckFailedException":
        return True
    if code == "TransactionCanceledException":
        return "ConditionalCheckFailed" in extract_transaction_cancellation_reasons(exc)
    return False


def translate_dynamodb_error(
    exc: ClientError,
    *,
    operation: str,
    default_message: str,
) -> Exception:
    """Map raw boto3 ClientError into safe application exceptions without leaking internals."""
    code = exc.response.get("Error", {}).get("Code", "UnknownError")
    logger.error(
        "DynamoDB operation failed",
        extra={"extra_fields": {"operation": operation, "error_code": code}},
    )
    if code in _THROTTLING_CODES:
        return ServiceUnavailableError(
            "Database capacity is temporarily throttled. Please retry shortly."
        )
    if code == "TransactionConflictException":
        return ConflictError(
            "Operation conflicted with a concurrent database transaction. Please retry."
        )
    return ExternalServiceError(default_message)
