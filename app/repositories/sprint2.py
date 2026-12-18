"""DynamoDB repositories for donations, missions, and participation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    ConflictError,
    ExternalServiceError,
    ForbiddenError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.db.dynamodb import (
    encode_cursor,
    get_dynamodb_clients,
    is_conditional_check_failed,
    normalize_dynamodb_value,
    serialize_item,
)

logger = get_logger(__name__)


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class DonationsRepository:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client, self.resource = get_dynamodb_clients(self.settings)
        self.table = self.resource.Table(self.settings.dynamodb_donations_table)

    def create(self, *, organization_id: str, created_by: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        donation_id = str(uuid.uuid4())
        quantity = int(payload["quantity"])
        city_lower = str(payload.get("pickup_city", "")).strip().lower()
        item = {
            "PK": f"ORG#{organization_id}",
            "SK": f"DONATION#{donation_id}",
            "GSI1PK": f"DONATION#{donation_id}",
            "GSI1SK": "METADATA",
            "GSI2PK": "DONATION_POOL",
            "GSI2SK": f"AVAILABLE#{city_lower}#{donation_id}",
            "donation_id": donation_id,
            "organization_id": organization_id,
            "created_by": created_by,
            "donor_id": created_by,
            **payload,
            "quantity": quantity,
            "committed_quantity": int(payload.get("committed_quantity") or quantity),
            "item_type": payload.get("item_type"),
            "collected_quantity": 0,
            "remaining_quantity": int(payload.get("committed_quantity") or quantity),
            "available_quantity": quantity,
            "reserved_quantity": 0,
            "version": 1,
            "status": "AVAILABLE",
            "created_at": now,
            "updated_at": now,
        }
        try:
            self.table.put_item(
                Item=normalize_dynamodb_value(item),
                ConditionExpression="attribute_not_exists(PK)",
            )
            return item
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Donation already exists.") from exc
            raise ExternalServiceError("Failed to create donation.") from exc

    def get_by_id(self, donation_id: str) -> dict[str, Any] | None:
        resp = self.table.query(
            IndexName="GSI1",
            KeyConditionExpression=Key("GSI1PK").eq(f"DONATION#{donation_id}")
            & Key("GSI1SK").eq("METADATA"),
            Limit=1,
        )
        items = resp.get("Items", [])
        return items[0] if items else None

    def list_for_org(self, organization_id: str, limit: int = 25, cursor: str | None = None):
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("PK").eq(f"ORG#{organization_id}")
            & Key("SK").begins_with("DONATION#"),
            "Limit": limit,
        }
        if cursor:
            from app.db.dynamodb import decode_cursor

            kwargs["ExclusiveStartKey"] = decode_cursor(
                cursor, required_keys=frozenset({"PK", "SK"}),
                expected_partition=("PK", f"ORG#{organization_id}")
            )
        resp = self.table.query(**kwargs)
        return resp.get("Items", []), encode_cursor(resp.get("LastEvaluatedKey"))

    def update(self, donation_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        current = self.get_by_id(donation_id)
        if current is None:
            raise NotFoundError("Donation not found.")
        payload = {**updates, "updated_at": utc_now()}
        names: dict[str, str] = {}
        values: dict[str, Any] = {}
        set_parts = []
        remove_parts = []
        for i, (field, value) in enumerate(payload.items()):
            nk, vk = f"#f{i}", f":v{i}"
            names[nk] = field
            if value is None:
                remove_parts.append(nk)
            else:
                values[vk] = value
                set_parts.append(f"{nk} = {vk}")
        expression = " ".join(p for p in ([f"SET {', '.join(set_parts)}"] if set_parts else []) + ([f"REMOVE {', '.join(remove_parts)}"] if remove_parts else []))
        kwargs: dict[str, Any] = {
            "Key": {"PK": f"ORG#{current['organization_id']}", "SK": f"DONATION#{donation_id}"},
            "UpdateExpression": expression,
            "ConditionExpression": "attribute_exists(PK) AND updated_at = :current_updated_at",
            "ExpressionAttributeNames": names,
            "ReturnValues": "ALL_NEW",
        }
        values[":current_updated_at"] = current["updated_at"]
        if values:
            kwargs["ExpressionAttributeValues"] = normalize_dynamodb_value(values)
        try:
            return self.table.update_item(**kwargs)["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                if not self.get_by_id(donation_id):
                    raise NotFoundError("Donation not found.") from exc
                raise ConflictError("Donation changed concurrently.") from exc
            raise ExternalServiceError("Failed to update donation.") from exc

    def cancel(self, donation_id: str) -> dict[str, Any]:
        return self.update(donation_id, {"status": "CANCELLED"})


class MissionsRepository:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client, self.resource = get_dynamodb_clients(self.settings)
        self.table = self.resource.Table(self.settings.dynamodb_missions_table)
        self.participations = self.resource.Table(
            self.settings.dynamodb_mission_participations_table
        )

    def create(self, *, organization_id: str, created_by: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        mission_id = str(uuid.uuid4())
        city, state = str(payload["location_city"]).lower(), str(payload["location_state"]).lower()
        category = str(payload["category"]).lower()
        item = {
            "PK": f"ORG#{organization_id}",
            "SK": f"MISSION#{mission_id}",
            "GSI1PK": f"MISSION#{mission_id}",
            "GSI1SK": "METADATA",
            "GSI2PK": "STATUS#DRAFT",
            "GSI2SK": f"{city}#{state}#{category}#{payload['starts_at']}#{mission_id}",
            "mission_id": mission_id,
            "organization_id": organization_id,
            "created_by": created_by,
            "participant_count": 0,
            "status": "DRAFT",
            "requirements": payload.get("requirements") or [],
            **payload,
            "created_at": now,
            "updated_at": now,
        }
        self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(PK)")
        return item

    def get_by_id(self, mission_id: str) -> dict[str, Any] | None:
        resp = self.table.query(
            IndexName="GSI1",
            KeyConditionExpression=Key("GSI1PK").eq(f"MISSION#{mission_id}")
            & Key("GSI1SK").eq("METADATA"),
            Limit=1,
        )
        items = resp.get("Items", [])
        return items[0] if items else None

    def list_for_org(self, organization_id: str, limit: int = 25, cursor: str | None = None):
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("PK").eq(f"ORG#{organization_id}")
            & Key("SK").begins_with("MISSION#"),
            "Limit": limit,
        }
        if cursor:
            from app.db.dynamodb import decode_cursor
            kwargs["ExclusiveStartKey"] = decode_cursor(cursor, required_keys=frozenset({"PK", "SK"}), expected_partition=("PK", f"ORG#{organization_id}"))
        resp = self.table.query(**kwargs)
        return resp.get("Items", []), encode_cursor(resp.get("LastEvaluatedKey"))

    def discover(self, *, city: str | None, state: str | None, category: str | None,
                 status: str | None, limit: int, cursor: str | None):
        status_key = f"STATUS#{(status or 'OPEN').upper()}"
        if status and status.upper() != "OPEN":
            status_key = f"STATUS#{status.upper()}"
        prefix = ""
        if city:
            prefix = city.lower()
            if state:
                prefix += f"#{state.lower()}"
            if category:
                prefix += f"#{category.lower()}"
        key_expr = Key("GSI2PK").eq(status_key)
        if prefix:
            key_expr = key_expr & Key("GSI2SK").begins_with(prefix)
        kwargs: dict[str, Any] = {"IndexName": "GSI2", "KeyConditionExpression": key_expr, "Limit": limit}
        if cursor:
            from app.db.dynamodb import decode_cursor
            kwargs["ExclusiveStartKey"] = decode_cursor(cursor, required_keys=frozenset({"GSI2PK", "GSI2SK"}), expected_partition=("GSI2PK", status_key))
        resp = self.table.query(**kwargs)
        items = resp.get("Items", [])
        if city:
            items = [i for i in items if str(i.get("location_city", "")).lower() == city.lower()]
        if state:
            items = [i for i in items if str(i.get("location_state", "")).lower() == state.lower()]
        if category:
            items = [i for i in items if str(i.get("category", "")).lower() == category.lower()]
        if status and status.upper() != "OPEN":
            items = [i for i in items if i.get("status") == status.upper()]
        return items, encode_cursor(resp.get("LastEvaluatedKey"))

    def update(self, mission_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        current = self.get_by_id(mission_id)
        if current is None:
            raise NotFoundError("Mission not found.")
        payload = {**updates, "updated_at": utc_now()}
        names, values, set_parts, remove_parts = {}, {}, [], []
        for i, (field, value) in enumerate(payload.items()):
            nk, vk = f"#f{i}", f":v{i}"
            names[nk] = field
            if value is None:
                remove_parts.append(nk)
            else:
                values[vk] = value
                set_parts.append(f"{nk} = {vk}")
        expression = " ".join(p for p in ([f"SET {', '.join(set_parts)}"] if set_parts else []) + ([f"REMOVE {', '.join(remove_parts)}"] if remove_parts else []))
        return self.table.update_item(
            Key={"PK": current["PK"], "SK": current["SK"]},
            UpdateExpression=expression,
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values or None,
            ReturnValues="ALL_NEW",
        )["Attributes"]

    def set_status(self, mission_id: str, status: str) -> dict[str, Any]:
        current = self.get_by_id(mission_id)
        if current is None:
            raise NotFoundError("Mission not found.")
        city, state = str(current["location_city"]).lower(), str(current["location_state"]).lower()
        category = str(current["category"]).lower()
        gsi2sk = f"{city}#{state}#{category}#{current['starts_at']}#{mission_id}"
        resp = self.table.update_item(
            Key={"PK": current["PK"], "SK": current["SK"]},
            UpdateExpression="SET #status = :status, GSI2PK = :pk, GSI2SK = :sk, updated_at = :now",
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={":status": status, ":pk": f"STATUS#{status}", ":sk": gsi2sk, ":now": utc_now()},
            ReturnValues="ALL_NEW",
        )
        return resp["Attributes"]

    def join(self, mission_id: str, user_id: str) -> dict[str, Any]:
        mission = self.get_by_id(mission_id)
        if mission is None:
            raise NotFoundError("Mission not found.")
        if mission.get("status") != "OPEN":
            raise ConflictError("Mission is not open for joining.")
        now_dt = datetime.now(UTC)
        ends_at = datetime.fromisoformat(str(mission["ends_at"]).replace("Z", "+00:00"))
        if ends_at <= now_dt:
            raise ConflictError("Mission participation window has ended.")
        if int(mission.get("participant_count", 0)) >= int(mission["capacity"]):
            raise ConflictError("Mission is full.")
        now = utc_now()
        participation_id = str(uuid.uuid4())
        participation = {
            "PK": f"MISSION#{mission_id}",
            "SK": f"USER#{user_id}",
            "GSI1PK": f"USER#{user_id}",
            "GSI1SK": f"MISSION#{mission_id}",
            "participation_id": participation_id,
            "mission_id": mission_id,
            "user_id": user_id,
            "organization_id": mission["organization_id"],
            "status": "JOINED",
            "joined_at": now,
            "updated_at": now,
        }
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_mission_participations_table,
                            "Item": serialize_item(participation),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_missions_table,
                            "Key": serialize_item({"PK": mission["PK"], "SK": mission["SK"]}),
                            "UpdateExpression": "SET participant_count = participant_count + :one",
                            "ConditionExpression": "#status = :open AND participant_count < #capacity",
                            "ExpressionAttributeNames": {"#status": "status", "#capacity": "capacity"},
                            "ExpressionAttributeValues": serialize_item({":one": 1, ":open": "OPEN"}),
                        }
                    },
                ]
            )
            return participation
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            logger.error(
                "Mission join transaction failed",
                extra={"extra_fields": {"error_code": code, "message": exc.response["Error"].get("Message")}},
            )
            if code == "TransactionCanceledException" or is_conditional_check_failed(exc):
                raise ConflictError("Participation conflict, duplicate join, or mission capacity/status changed.") from exc
            raise ExternalServiceError("Failed to join mission.") from exc

    def leave(self, mission_id: str, user_id: str) -> None:
        try:
            current = self.participations.get_item(
                Key={"PK": f"MISSION#{mission_id}", "SK": f"USER#{user_id}"}
            ).get("Item")
        except ClientError as exc:
            raise ExternalServiceError("Failed to load participation.") from exc
        if current is None:
            raise NotFoundError("Participation not found.")
        if current.get("status") == "WITHDRAWN":
            return
        mission = self.get_by_id(mission_id)
        if mission is None:
            raise NotFoundError("Mission not found.")
        now_dt = datetime.now(UTC)
        starts_at = datetime.fromisoformat(str(mission["starts_at"]).replace("Z", "+00:00"))
        if starts_at <= now_dt:
            raise ConflictError("Mission leave window has closed.")
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_mission_participations_table,
                            "Key": serialize_item({"PK": f"MISSION#{mission_id}", "SK": f"USER#{user_id}"}),
                            "UpdateExpression": "SET #status = :withdrawn, updated_at = :now",
                            "ConditionExpression": "#status = :joined",
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item({":withdrawn": "WITHDRAWN", ":joined": "JOINED", ":now": utc_now()}),
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_missions_table,
                            "Key": serialize_item({"PK": mission["PK"], "SK": mission["SK"]}),
                            "UpdateExpression": "SET participant_count = participant_count - :one",
                            "ConditionExpression": "participant_count > :zero",
                            "ExpressionAttributeValues": serialize_item({":one": 1, ":zero": 0}),
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Participation or mission changed concurrently.") from exc
            raise ExternalServiceError("Failed to leave mission.") from exc

    def list_user_missions(self, user_id: str) -> list[dict[str, Any]]:
        resp = self.participations.query(
            IndexName="GSI1",
            KeyConditionExpression=Key("GSI1PK").eq(f"USER#{user_id}")
            & Key("GSI1SK").begins_with("MISSION#"),
        )
        return resp.get("Items", [])


class MissionExecutionRepository:
    """Execution, proof, review and completion persistence."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client, self.resource = get_dynamodb_clients(self.settings)
        self.table = self.resource.Table(
            self.settings.dynamodb_mission_participations_table
        )

    def get_participation(
        self, mission_id: str, participation_id: str
    ) -> dict[str, Any] | None:
        resp = self.table.query(
            KeyConditionExpression=Key("PK").eq(f"MISSION#{mission_id}")
            & Key("SK").begins_with("USER#")
        )
        for item in resp.get("Items", []):
            if item.get("participation_id") == participation_id:
                return item
        return None

    def get_participation_by_user(
        self, mission_id: str, user_id: str
    ) -> dict[str, Any] | None:
        resp = self.table.get_item(
            Key={"PK": f"MISSION#{mission_id}", "SK": f"USER#{user_id}"}
        )
        return resp.get("Item")

    def transition_start(self, mission_id: str, user_id: str) -> dict[str, Any]:
        now = utc_now()
        try:
            resp = self.table.update_item(
                Key={"PK": f"MISSION#{mission_id}", "SK": f"USER#{user_id}"},
                UpdateExpression="SET #status = :next, updated_at = :now",
                ConditionExpression="#status = :joined",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":joined": "JOINED",
                    ":next": "IN_PROGRESS",
                    ":now": now,
                },
                ReturnValues="ALL_NEW",
            )
            return resp["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Participation cannot be started from its current state.") from exc
            raise ExternalServiceError("Failed to start participation.") from exc

    def submit_proof(
        self,
        *,
        mission_id: str,
        participation_id: str,
        user_id: str,
        description: str,
        evidence_urls: list[str],
    ) -> dict[str, Any]:
        participation = self.get_participation_by_user(mission_id, user_id)
        if participation is None or participation.get("participation_id") != participation_id:
            raise NotFoundError("Participation not found.")
        expected_status = participation.get("status")
        if expected_status not in {"IN_PROGRESS", "REJECTED"}:
            raise ConflictError("Participation is not eligible for proof submission.")

        now = utc_now()
        proof_id = str(uuid.uuid4())
        proof = {
            "PK": f"PARTICIPATION#{participation_id}",
            "SK": f"PROOF#{now}#{proof_id}",
            "GSI2PK": f"MISSION#{mission_id}",
            "GSI2SK": f"SUBMITTED#{now}#{proof_id}",
            "proof_id": proof_id,
            "mission_id": mission_id,
            "participation_id": participation_id,
            "user_id": user_id,
            "description": description,
            "evidence_urls": evidence_urls,
            "submitted_at": now,
            "status": "SUBMITTED",
        }
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_mission_participations_table,
                            "Item": serialize_item(proof),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_mission_participations_table,
                            "Key": serialize_item(
                                {"PK": f"MISSION#{mission_id}", "SK": f"USER#{user_id}"}
                            ),
                            "UpdateExpression": "SET #status = :submitted, updated_at = :now",
                            "ConditionExpression": "#status = :expected_status",
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":expected_status": expected_status,
                                    ":submitted": "SUBMITTED",
                                    ":now": now,
                                }
                            ),
                        }
                    },
                ]
            )
            return proof
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError(
                    "Proof submission conflicted with participation state."
                ) from exc
            raise ExternalServiceError("Failed to submit proof.") from exc

    def list_proofs(self, mission_id: str, participation_id: str) -> list[dict[str, Any]]:
        resp = self.table.query(
            KeyConditionExpression=Key("PK").eq(f"PARTICIPATION#{participation_id}")
            & Key("SK").begins_with("PROOF#")
        )
        return [i for i in resp.get("Items", []) if i.get("mission_id") == mission_id]

    def list_submissions(self, mission_id: str) -> list[dict[str, Any]]:
        resp = self.table.query(
            IndexName="GSI2",
            KeyConditionExpression=Key("GSI2PK").eq(f"MISSION#{mission_id}")
            & Key("GSI2SK").begins_with("SUBMITTED#"),
        )
        return resp.get("Items", [])

    def review(
        self,
        *,
        mission_id: str,
        participation_id: str,
        reviewer_id: str,
        decision: str,
        rejection_reason: str | None,
        review_notes: str | None,
    ) -> dict[str, Any]:
        proofs = self.list_proofs(mission_id, participation_id)
        if not proofs:
            raise NotFoundError("Submission not found.")
        latest = max(proofs, key=lambda i: i["submitted_at"])
        if latest.get("status") != "SUBMITTED":
            raise ConflictError("Submission has already been reviewed.")
        participation = self.get_participation(mission_id, participation_id)
        if participation is None or participation.get("status") != "SUBMITTED":
            raise ConflictError("Participation is not awaiting review.")
        if participation.get("user_id") == reviewer_id:
            raise ForbiddenError("A volunteer cannot review their own submission.")

        now = utc_now()
        proof_status = "APPROVED" if decision == "APPROVE" else "REJECTED"
        participation_status = "COMPLETED" if decision == "APPROVE" else "REJECTED"
        transact_items: list[dict[str, Any]] = [
            {
                "Update": {
                    "TableName": self.settings.dynamodb_mission_participations_table,
                    "Key": serialize_item({"PK": latest["PK"], "SK": latest["SK"]}),
                    "UpdateExpression": (
                        "SET #status = :proof_status, reviewer_id = :reviewer,"
                        " reviewed_at = :now, rejection_reason = :reason,"
                        " review_notes = :notes, GSI2SK = :gsi2sk"
                    ),
                    "ConditionExpression": "#status = :submitted",
                    "ExpressionAttributeNames": {"#status": "status"},
                    "ExpressionAttributeValues": serialize_item(
                        {
                            ":submitted": "SUBMITTED",
                            ":proof_status": proof_status,
                            ":reviewer": reviewer_id,
                            ":now": now,
                            ":reason": rejection_reason or "",
                            ":notes": review_notes or "",
                            ":gsi2sk": f"{proof_status}#{now}#{latest['proof_id']}",
                        }
                    ),
                }
            },
            {
                "Update": {
                    "TableName": self.settings.dynamodb_mission_participations_table,
                    "Key": serialize_item(
                        {
                            "PK": f"MISSION#{mission_id}",
                            "SK": f"USER#{participation['user_id']}",
                        }
                    ),
                    "UpdateExpression": "SET #status = :participation_status, updated_at = :now"
                    + (", completed_at = :now" if decision == "APPROVE" else ""),
                    "ConditionExpression": "#status = :submitted",
                    "ExpressionAttributeNames": {"#status": "status"},
                    "ExpressionAttributeValues": serialize_item(
                        {
                            ":submitted": "SUBMITTED",
                            ":participation_status": participation_status,
                            ":now": now,
                        }
                    ),
                }
            },
        ]
        if decision == "APPROVE":
            completion = {
                "PK": f"PARTICIPATION#{participation_id}",
                "SK": "COMPLETION",
                "mission_id": mission_id,
                "participation_id": participation_id,
                "user_id": participation["user_id"],
                "completed_at": now,
            }
            outbox = {
                "PK": f"OUTBOX#MISSION#{mission_id}",
                "SK": f"COMPLETION#{participation_id}",
                "event_type": "MISSION_PARTICIPATION_COMPLETED",
                "payload": {
                    "mission_id": mission_id,
                    "participation_id": participation_id,
                    "user_id": participation["user_id"],
                },
                "created_at": now,
                "processed": False,
            }
            transact_items.extend(
                [
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_mission_participations_table,
                            "Item": serialize_item(completion),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_mission_participations_table,
                            "Item": serialize_item(outbox),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                ]
            )
        try:
            self.client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            logger.error(
                "Mission review transaction failed",
                extra={"extra_fields": {
                    "error_code": exc.response["Error"]["Code"],
                    "message": exc.response["Error"].get("Message"),
                }},
            )
            if is_conditional_check_failed(exc):
                raise ConflictError("Submission or completion has already changed.") from exc
            raise ExternalServiceError("Failed to record review.") from exc
        latest.update(
            {
                "status": proof_status,
                "reviewer_id": reviewer_id,
                "reviewed_at": now,
                "rejection_reason": rejection_reason,
                "review_notes": review_notes,
            }
        )
        return latest
