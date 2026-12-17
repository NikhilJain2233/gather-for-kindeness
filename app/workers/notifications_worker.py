"""SQS worker processing mid-route reroute, cold-wave, and delivery alerts."""

from __future__ import annotations

import json
from typing import Any

from botocore.exceptions import ClientError

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.dynamodb import get_aws_service_client

logger = get_logger(__name__)


def handler(event: dict[str, Any], _context: Any) -> dict[str, list[dict[str, str]]]:
    """Process SQS Records and publish critical winter alerts to SNS when configured."""
    settings = get_settings()
    configure_logging(
        level=settings.log_level,
        service_name=f"{settings.app_name}-worker",
        environment=settings.environment,
    )

    records = event.get("Records") or []
    failures: list[dict[str, str]] = []
    sns_topic = settings.sns_alerts_topic_arn
    sns = get_aws_service_client("sns", settings) if sns_topic else None

    for record in records:
        message_id = str(record.get("messageId", "unknown"))
        try:
            body = json.loads(str(record.get("body", "{}")))
            event_type = str(body.get("event_type", "UNKNOWN"))
            payload = body.get("payload") or {}

            logger.info(
                "Processed dispatch notification",
                extra={"extra_fields": {"event_type": event_type, "message_id": message_id}},
            )
            if sns and sns_topic and event_type in {"MIDROUTE_REROUTE_ALERT", "COLD_WAVE_ALERT"}:
                sns.publish(
                    TopicArn=sns_topic,
                    Subject=f"Blanket Run Alert: {event_type}",
                    Message=json.dumps({"event_type": event_type, "payload": payload}),
                )
        except (json.JSONDecodeError, ClientError) as exc:
            logger.error(
                "Dispatch notification record failed",
                extra={
                    "extra_fields": {
                        "message_id": message_id,
                        "error_type": type(exc).__name__,
                    }
                },
            )
            failures.append({"itemIdentifier": message_id})

    return {"batchItemFailures": failures}
