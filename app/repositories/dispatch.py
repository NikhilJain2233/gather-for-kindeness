"""DynamoDB repository for shelter needs, atomic pool claims, rerouting, and events."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.db.dynamodb import (
    extract_transaction_cancellation_reasons,
    get_dynamodb_clients,
    is_conditional_check_failed,
    normalize_dynamodb_value,
    serialize_item,
    translate_dynamodb_error,
)


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def generate_numeric_code(length: int = 6) -> str:
    """Generate a cryptographically random fixed-width numeric verification code."""
    return "".join(str(secrets.randbelow(10)) for _ in range(length))


def hash_verification_code(code: str) -> str:
    """Compute SHA-256 hex digest for OTP/PIN storage without keeping plaintext."""
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


def compute_cold_wave_severity(min_temp_c: float, settings: Settings) -> str:
    """Classify shelter urgency from minimum night temperature."""
    if min_temp_c <= settings.cold_wave_critical_temp_c:
        return "CRITICAL"
    if min_temp_c <= settings.cold_wave_high_temp_c:
        return "HIGH"
    return "NORMAL"


class DispatchRepository:
    """Transactional DynamoDB operations for winter blanket relief logistics."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client, self.resource = get_dynamodb_clients(self.settings)
        self.table = self.resource.Table(self.settings.dynamodb_donations_table)

    # ------------------------------------------------------------------
    # Shelter Needs
    # ------------------------------------------------------------------

    def create_shelter_need(
        self,
        *,
        organization: dict[str, Any],
        created_by: str,
        title: str,
        item_category: str,
        needed_quantity: int,
        min_temp_c: float,
        lat: float | None,
        lng: float | None,
        contact_hint: str | None,
    ) -> dict[str, Any]:
        now = utc_now()
        need_id = str(uuid.uuid4())
        org_id = str(organization["organization_id"])
        shelter_name = str(organization.get("name") or organization["organization_name"])
        city = str(organization.get("city") or "Delhi")
        city_lower = city.strip().lower()
        severity = compute_cold_wave_severity(min_temp_c, self.settings)

        item: dict[str, Any] = {
            "PK": f"ORG#{org_id}",
            "SK": f"NEED#{need_id}",
            "GSI1PK": f"NEED#{need_id}",
            "GSI1SK": "METADATA",
            "GSI2PK": "SHELTER_NEED",
            "GSI2SK": f"OPEN#{city_lower}#{need_id}",
            "need_id": need_id,
            "organization_id": org_id,
            "shelter_name": shelter_name,
            "title": title,
            "city": city,
            "state": organization.get("state"),
            "item_category": item_category,
            "needed_quantity": needed_quantity,
            "in_transit_quantity": 0,
            "fulfilled_quantity": 0,
            "remaining_unclaimed_need": needed_quantity,
            "min_temp_c": min_temp_c,
            "severity": severity,
            "lat": lat,
            "lng": lng,
            "contact_hint": contact_hint,
            "version": 1,
            "status": "OPEN",
            "created_by": created_by,
            "created_at": now,
            "updated_at": now,
        }
        try:
            self.table.put_item(
                Item=normalize_dynamodb_value(item),
                ConditionExpression="attribute_not_exists(SK)",
            )
            return item
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="create_shelter_need",
                default_message="Failed to create shelter need.",
            ) from exc

    def get_shelter_need(self, need_id: str) -> dict[str, Any] | None:
        try:
            resp = self.table.query(
                IndexName="GSI1",
                KeyConditionExpression=(
                    Key("GSI1PK").eq(f"NEED#{need_id}") & Key("GSI1SK").eq("METADATA")
                ),
                Limit=1,
            )
            items = resp.get("Items", [])
            return items[0] if items else None
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="get_shelter_need",
                default_message="Failed to fetch shelter need.",
            ) from exc

    def list_shelter_needs(
        self,
        *,
        status: str | None = "OPEN",
        city: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        key_expr = Key("GSI2PK").eq("SHELTER_NEED")
        if status and city:
            key_expr = key_expr & Key("GSI2SK").begins_with(
                f"{status.upper()}#{city.strip().lower()}#"
            )
        elif status:
            key_expr = key_expr & Key("GSI2SK").begins_with(f"{status.upper()}#")

        try:
            resp = self.table.query(
                IndexName="GSI2",
                KeyConditionExpression=key_expr,
                Limit=limit,
            )
            items = resp.get("Items", [])
            if city and not status:
                city_lower = city.strip().lower()
                items = [i for i in items if str(i.get("city", "")).lower() == city_lower]
            return items
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="list_shelter_needs",
                default_message="Failed to query shelter needs.",
            ) from exc

    def list_shelter_needs_for_org(
        self, organization_id: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        try:
            resp = self.table.query(
                KeyConditionExpression=(
                    Key("PK").eq(f"ORG#{organization_id}") & Key("SK").begins_with("NEED#")
                ),
                Limit=limit,
            )
            return resp.get("Items", [])
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="list_shelter_needs_for_org",
                default_message="Failed to list organization shelter needs.",
            ) from exc

    def list_available_donations(
        self, *, city: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        key_expr = Key("GSI2PK").eq("DONATION_POOL")
        if city:
            key_expr = key_expr & Key("GSI2SK").begins_with(
                f"AVAILABLE#{city.strip().lower()}#"
            )
        else:
            key_expr = key_expr & Key("GSI2SK").begins_with("AVAILABLE#")

        try:
            resp = self.table.query(
                IndexName="GSI2",
                KeyConditionExpression=key_expr,
                Limit=limit,
            )
            return [
                item
                for item in resp.get("Items", [])
                if int(item.get("available_quantity", 0)) > 0
                and item.get("status") == "AVAILABLE"
            ]
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="list_available_donations",
                default_message="Failed to query available donations.",
            ) from exc

    def update_shelter_need_metrics(
        self,
        *,
        need: dict[str, Any],
        needed_quantity: int,
        remaining_unclaimed_need: int,
        status: str,
        min_temp_c: float,
        severity: str,
        expected_version: int,
    ) -> dict[str, Any]:
        now = utc_now()
        city_lower = str(need.get("city", "delhi")).strip().lower()
        new_gsi2sk = f"{status}#{city_lower}#{need['need_id']}"
        try:
            resp = self.table.update_item(
                Key={"PK": need["PK"], "SK": need["SK"]},
                UpdateExpression=(
                    "SET needed_quantity = :needed,"
                    " remaining_unclaimed_need = :rem,"
                    " #status = :status,"
                    " GSI2SK = :gsi2sk,"
                    " min_temp_c = :temp,"
                    " severity = :sev,"
                    " version = version + :one,"
                    " updated_at = :now"
                ),
                ConditionExpression="attribute_exists(SK) AND version = :expected_v",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues=normalize_dynamodb_value(
                    {
                        ":needed": needed_quantity,
                        ":rem": remaining_unclaimed_need,
                        ":status": status,
                        ":gsi2sk": new_gsi2sk,
                        ":temp": min_temp_c,
                        ":sev": severity,
                        ":one": 1,
                        ":expected_v": expected_version,
                        ":now": now,
                    }
                ),
                ReturnValues="ALL_NEW",
            )
            return resp["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Shelter need changed concurrently. Please retry.") from exc
            raise translate_dynamodb_error(
                exc,
                operation="update_shelter_need_metrics",
                default_message="Failed to update shelter need.",
            ) from exc

    # ------------------------------------------------------------------
    # Dispatch Runs & Atomic Partial Claims
    # ------------------------------------------------------------------

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        try:
            resp = self.table.get_item(Key={"PK": f"RUN#{run_id}", "SK": "METADATA"})
            return resp.get("Item")
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="get_run",
                default_message="Failed to fetch dispatch run.",
            ) from exc

    def list_runs_for_volunteer(self, volunteer_id: str, limit: int = 50) -> list[dict[str, Any]]:
        try:
            resp = self.table.query(
                IndexName="GSI1",
                KeyConditionExpression=Key("GSI1PK").eq(f"VOLUNTEER#{volunteer_id}"),
                ScanIndexForward=False,
                Limit=limit,
            )
            return resp.get("Items", [])
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="list_runs_for_volunteer",
                default_message="Failed to list volunteer dispatch runs.",
            ) from exc

    def list_runs_for_shelter_need(self, need_id: str, limit: int = 50) -> list[dict[str, Any]]:
        try:
            resp = self.table.query(
                IndexName="GSI2",
                KeyConditionExpression=Key("GSI2PK").eq(f"SHELTER_NEED#{need_id}"),
                Limit=limit,
            )
            return resp.get("Items", [])
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="list_runs_for_shelter_need",
                default_message="Failed to list runs for shelter need.",
            ) from exc

    def list_active_runs_for_campaign(
        self, need_id: str, donation_id: str
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        query: dict[str, Any] = {
            "IndexName": "GSI2",
            "KeyConditionExpression": Key("GSI2PK").eq(f"SHELTER_NEED#{need_id}"),
        }
        try:
            while True:
                response = self.table.query(**query)
                items.extend(response.get("Items", []))
                last_key = response.get("LastEvaluatedKey")
                if not last_key:
                    break
                query["ExclusiveStartKey"] = last_key
            return [
                item
                for item in items
                if item.get("donation_id") == donation_id
                and item.get("status") in {"IN_TRANSIT", "REROUTE_NEEDED"}
            ]
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="list_active_runs_for_campaign",
                default_message="Failed to list active campaign runs.",
            ) from exc

    def update_run_location(
        self, run_id: str, volunteer_id: str, latitude: float, longitude: float
    ) -> dict[str, Any]:
        now = utc_now()
        try:
            response = self.table.update_item(
                Key={"PK": f"RUN#{run_id}", "SK": "METADATA"},
                UpdateExpression="SET shared_location = :location",
                ConditionExpression=(
                    "volunteer_id = :volunteer AND "
                    "#status IN (:in_transit, :reroute)"
                ),
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":location": normalize_dynamodb_value(
                        {
                            "latitude": latitude,
                            "longitude": longitude,
                            "updated_at": now,
                        }
                    ),
                    ":volunteer": volunteer_id,
                    ":in_transit": "IN_TRANSIT",
                    ":reroute": "REROUTE_NEEDED",
                },
                ReturnValues="ALL_NEW",
            )
            return response["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ForbiddenError(
                    "Only the assigned volunteer can share location for an active run."
                ) from exc
            raise translate_dynamodb_error(
                exc,
                operation="update_run_location",
                default_message="Failed to update shared run location.",
            ) from exc

    def delete_run_location(self, run_id: str, volunteer_id: str) -> None:
        try:
            self.table.update_item(
                Key={"PK": f"RUN#{run_id}", "SK": "METADATA"},
                UpdateExpression="REMOVE shared_location",
                ConditionExpression="volunteer_id = :volunteer",
                ExpressionAttributeValues={":volunteer": volunteer_id},
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ForbiddenError(
                    "Only the assigned volunteer can stop sharing location."
                ) from exc
            raise translate_dynamodb_error(
                exc,
                operation="delete_run_location",
                default_message="Failed to remove shared run location.",
            ) from exc

    def list_recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        try:
            resp = self.table.query(
                IndexName="GSI2",
                KeyConditionExpression=Key("GSI2PK").eq("DISPATCH_EVENT"),
                ScanIndexForward=False,
                Limit=limit,
            )
            return resp.get("Items", [])
        except ClientError as exc:
            raise translate_dynamodb_error(
                exc,
                operation="list_recent_events",
                default_message="Failed to query dispatch telemetry.",
            ) from exc

    def atomic_claim_run(
        self,
        *,
        donation: dict[str, Any],
        need: dict[str, Any],
        volunteer_id: str,
        quantity: int,
        vehicle_type: str,
        distance_km: float | None,
        expected_donation_version: int | None,
        expected_need_version: int | None,
    ) -> tuple[dict[str, Any], str, str]:
        """Atomically reserve donation stock, cover shelter need, and issue OTP/PIN."""
        now = utc_now()
        run_id = str(uuid.uuid4())
        event_id = str(uuid.uuid4())
        pickup_otp = generate_numeric_code(6)
        delivery_pin = generate_numeric_code(6)

        run_item: dict[str, Any] = {
            "PK": f"RUN#{run_id}",
            "SK": "METADATA",
            "GSI1PK": f"VOLUNTEER#{volunteer_id}",
            "GSI1SK": f"{now}#{run_id}",
            "GSI2PK": f"SHELTER_NEED#{need['need_id']}",
            "GSI2SK": f"CLAIMED#{run_id}",
            "run_id": run_id,
            "donation_id": donation["donation_id"],
            "donation_org_id": donation["organization_id"],
            "shelter_need_id": need["need_id"],
            "shelter_org_id": need["organization_id"],
            "shelter_name": need["shelter_name"],
            "volunteer_id": volunteer_id,
            "vehicle_type": vehicle_type,
            "claimed_quantity": quantity,
            "surplus_quantity": 0,
            "status": "CLAIMED",
            "pickup_otp_hash": hash_verification_code(pickup_otp),
            "delivery_pin_hash": hash_verification_code(delivery_pin),
            "proof_object_keys": [],
            "distance_km": distance_km,
            "version": 1,
            "created_at": now,
            "updated_at": now,
        }
        event_item = _build_event_item(
            run_id=run_id,
            event_id=event_id,
            event_type="CLAIM_COMMITTED",
            actor_id=volunteer_id,
            detail=(
                f"Claimed {quantity} units from donation {donation['donation_id']}"
                f" for {need['shelter_name']}."
            ),
            now=now,
        )

        don_condition = "#status = :available AND available_quantity >= :qty"
        don_values: dict[str, Any] = {
            ":qty": quantity,
            ":zero": 0,
            ":one": 1,
            ":available": "AVAILABLE",
            ":now": now,
        }
        if expected_donation_version is not None:
            don_condition += " AND (attribute_not_exists(version) OR version = :exp_don_v)"
            don_values[":exp_don_v"] = expected_donation_version

        need_condition = "#status = :open AND remaining_unclaimed_need >= :qty"
        need_values: dict[str, Any] = {
            ":qty": quantity,
            ":zero": 0,
            ":one": 1,
            ":open": "OPEN",
            ":now": now,
        }
        if expected_need_version is not None:
            need_condition += " AND version = :exp_need_v"
            need_values[":exp_need_v"] = expected_need_version

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": donation["PK"], "SK": donation["SK"]}),
                            "UpdateExpression": (
                                "SET available_quantity = available_quantity - :qty,"
                                " reserved_quantity = if_not_exists(reserved_quantity, :zero)"
                                " + :qty, version = if_not_exists(version, :one) + :one,"
                                " updated_at = :now"
                            ),
                            "ConditionExpression": don_condition,
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(don_values),
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": need["PK"], "SK": need["SK"]}),
                            "UpdateExpression": (
                                "SET in_transit_quantity ="
                                " if_not_exists(in_transit_quantity, :zero) + :qty,"
                                " remaining_unclaimed_need = remaining_unclaimed_need - :qty,"
                                " version = if_not_exists(version, :one) + :one,"
                                " updated_at = :now"
                            ),
                            "ConditionExpression": need_condition,
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(need_values),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(run_item),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(event_item),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
            return run_item, pickup_otp, delivery_pin
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                reasons = extract_transaction_cancellation_reasons(exc)
                fallbacks = [
                    str(d["donation_id"])
                    for d in self.list_available_donations(limit=5)
                    if str(d["donation_id"]) != str(donation["donation_id"])
                    and int(d.get("available_quantity", 0)) >= 1
                ]
                msg = "Claim conflicted with concurrent stock or shelter need update."
                if len(reasons) >= 1 and reasons[0] == "ConditionalCheckFailed":
                    msg = (
                        "Donation stock was modified or exhausted concurrently."
                        " Select an alternate hub."
                    )
                elif len(reasons) >= 2 and reasons[1] == "ConditionalCheckFailed":
                    msg = "Shelter remaining need changed concurrently."
                raise ConflictError(
                    msg,
                    error_code="CONCURRENCY_CONFLICT",
                    details={"fallback_donation_ids": fallbacks},
                ) from exc
            raise translate_dynamodb_error(
                exc,
                operation="atomic_claim_run",
                default_message="Failed to commit atomic dispatch claim.",
            ) from exc

    def verify_pickup(
        self,
        *,
        run: dict[str, Any],
        volunteer_id: str,
        otp: str,
        actual_quantity: int | None,
        discrepancy_reason: str | None,
    ) -> dict[str, Any]:
        if run["volunteer_id"] != volunteer_id:
            raise ForbiddenError("Only the assigned volunteer can verify pickup.")
        if not hmac.compare_digest(
            hash_verification_code(otp), str(run["pickup_otp_hash"])
        ):
            raise ForbiddenError("Invalid pickup verification OTP.")

        now = utc_now()
        event_id = str(uuid.uuid4())
        collected = actual_quantity or int(run["claimed_quantity"])
        event_item = _build_event_item(
            run_id=str(run["run_id"]),
            event_id=event_id,
            event_type="PICKUP_VERIFIED",
            actor_id=volunteer_id,
            detail=f"Verified pickup of {collected} units for run {run['run_id']}.",
            now=now,
        )
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": run["PK"], "SK": "METADATA"}),
                            "UpdateExpression": (
                                "SET #status = :in_transit, collected_quantity = :col,"
                                " GSI2SK = :gsi2sk, discrepancy_reason = :reason,"
                                " version = version + :one, updated_at = :now"
                            ),
                            "ConditionExpression": "#status = :claimed",
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":claimed": "CLAIMED",
                                    ":in_transit": "IN_TRANSIT",
                                    ":col": collected,
                                    ":gsi2sk": f"IN_TRANSIT#{run['run_id']}",
                                    ":reason": discrepancy_reason or "",
                                    ":one": 1,
                                    ":now": now,
                                }
                            ),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(event_item),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Pickup has already been verified or cancelled.") from exc
            raise translate_dynamodb_error(
                exc,
                operation="verify_pickup",
                default_message="Failed to verify pickup.",
            ) from exc
        return self.get_run(str(run["run_id"])) or run

    def flag_run_for_reroute(
        self,
        *,
        run: dict[str, Any],
        surplus_quantity: int,
        suggested_need_id: str | None,
        actor_id: str,
    ) -> dict[str, Any]:
        now = utc_now()
        event_id = str(uuid.uuid4())
        event_item = _build_event_item(
            run_id=str(run["run_id"]),
            event_id=event_id,
            event_type="MIDROUTE_ALERT",
            actor_id=actor_id,
            detail=(
                f"Shelter need dropped; {surplus_quantity} surplus items flagged"
                f" (suggested target: {suggested_need_id or 'none'})."
            ),
            now=now,
        )
        update_expr = (
            "SET #status = :reroute, surplus_quantity = :surplus,"
            " GSI2SK = :gsi2sk, version = version + :one, updated_at = :now"
        )
        expr_vals: dict[str, Any] = {
            ":reroute": "REROUTE_NEEDED",
            ":surplus": surplus_quantity,
            ":gsi2sk": f"REROUTE_NEEDED#{run['run_id']}",
            ":one": 1,
            ":now": now,
            ":claimed": "CLAIMED",
            ":in_transit": "IN_TRANSIT",
        }
        if suggested_need_id:
            update_expr += ", suggested_reroute_need_id = :target"
            expr_vals[":target"] = suggested_need_id

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": run["PK"], "SK": "METADATA"}),
                            "UpdateExpression": update_expr,
                            "ConditionExpression": "#status IN (:claimed, :in_transit)",
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(expr_vals),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(event_item),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Run state changed before reroute alert applied.") from exc
            raise translate_dynamodb_error(
                exc,
                operation="flag_run_for_reroute",
                default_message="Failed to flag dispatch run for reroute.",
            ) from exc
        return self.get_run(str(run["run_id"])) or run

    def execute_reroute(
        self,
        *,
        run: dict[str, Any],
        old_need: dict[str, Any],
        target_need: dict[str, Any],
        reroute_quantity: int,
        actor_id: str,
        distance_km: float | None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        now = utc_now()
        event_id = str(uuid.uuid4())
        claimed_qty = int(run["claimed_quantity"])
        is_split = reroute_quantity < claimed_qty

        old_in_transit = int(old_need.get("in_transit_quantity", 0))
        old_after_transit = max(0, old_in_transit - reroute_quantity)
        old_remaining = max(
            0,
            int(old_need["needed_quantity"])
            - int(old_need.get("fulfilled_quantity", 0))
            - old_after_transit,
        )

        event_item = _build_event_item(
            run_id=str(run["run_id"]),
            event_id=event_id,
            event_type="REROUTE_EXECUTED",
            actor_id=actor_id,
            detail=(
                f"Rerouted {reroute_quantity} items from {old_need['shelter_name']}"
                f" to {target_need['shelter_name']}."
            ),
            now=now,
        )

        transact_items: list[dict[str, Any]] = [
            {
                "Update": {
                    "TableName": self.settings.dynamodb_donations_table,
                    "Key": serialize_item({"PK": old_need["PK"], "SK": old_need["SK"]}),
                    "UpdateExpression": (
                        "SET in_transit_quantity = in_transit_quantity - :qty,"
                        " remaining_unclaimed_need = :old_rem,"
                        " version = version + :one, updated_at = :now"
                    ),
                    "ConditionExpression": "in_transit_quantity >= :qty AND version = :old_ver",
                    "ExpressionAttributeValues": serialize_item(
                        {
                            ":qty": reroute_quantity,
                            ":old_rem": old_remaining,
                            ":one": 1,
                            ":old_ver": int(old_need["version"]),
                            ":now": now,
                        }
                    ),
                }
            },
            {
                "Update": {
                    "TableName": self.settings.dynamodb_donations_table,
                    "Key": serialize_item({"PK": target_need["PK"], "SK": target_need["SK"]}),
                    "UpdateExpression": (
                        "SET in_transit_quantity = if_not_exists(in_transit_quantity, :zero)"
                        " + :qty, remaining_unclaimed_need = remaining_unclaimed_need - :qty,"
                        " version = version + :one, updated_at = :now"
                    ),
                    "ConditionExpression": (
                        "#status = :open AND remaining_unclaimed_need >= :qty"
                        " AND version = :target_ver"
                    ),
                    "ExpressionAttributeNames": {"#status": "status"},
                    "ExpressionAttributeValues": serialize_item(
                        {
                            ":qty": reroute_quantity,
                            ":zero": 0,
                            ":open": "OPEN",
                            ":target_ver": int(target_need["version"]),
                            ":one": 1,
                            ":now": now,
                        }
                    ),
                }
            },
        ]

        split_run_id: str | None = None
        if is_split:
            split_run_id = str(uuid.uuid4())
            kept_qty = claimed_qty - reroute_quantity
            rem_surplus = max(0, int(run.get("surplus_quantity", 0)) - reroute_quantity)
            primary_next_status = "REROUTE_NEEDED" if rem_surplus > 0 else "IN_TRANSIT"
            transact_items.append(
                {
                    "Update": {
                        "TableName": self.settings.dynamodb_donations_table,
                        "Key": serialize_item({"PK": run["PK"], "SK": "METADATA"}),
                        "UpdateExpression": (
                            "SET claimed_quantity = :kept,"
                            " #status = :pstatus, surplus_quantity = :rsurp,"
                            " GSI2SK = :gsi2sk, version = version + :one, updated_at = :now"
                        ),
                        "ConditionExpression": (
                            "version = :run_ver AND #status IN (:c, :t, :r)"
                        ),
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": serialize_item(
                            {
                                ":kept": kept_qty,
                                ":pstatus": primary_next_status,
                                ":rsurp": rem_surplus,
                                ":gsi2sk": f"{primary_next_status}#{run['run_id']}",
                                ":one": 1,
                                ":run_ver": int(run["version"]),
                                ":c": "CLAIMED",
                                ":t": "IN_TRANSIT",
                                ":r": "REROUTE_NEEDED",
                                ":now": now,
                            }
                        ),
                    }
                }
            )
            split_item: dict[str, Any] = {
                "PK": f"RUN#{split_run_id}",
                "SK": "METADATA",
                "GSI1PK": f"VOLUNTEER#{run['volunteer_id']}",
                "GSI1SK": f"{now}#{split_run_id}",
                "GSI2PK": f"SHELTER_NEED#{target_need['need_id']}",
                "GSI2SK": f"IN_TRANSIT#{split_run_id}",
                "run_id": split_run_id,
                "donation_id": run["donation_id"],
                "donation_org_id": run["donation_org_id"],
                "shelter_need_id": target_need["need_id"],
                "shelter_org_id": target_need["organization_id"],
                "shelter_name": target_need["shelter_name"],
                "volunteer_id": run["volunteer_id"],
                "vehicle_type": run["vehicle_type"],
                "claimed_quantity": reroute_quantity,
                "collected_quantity": reroute_quantity,
                "surplus_quantity": 0,
                "rerouted_from_need_id": old_need["need_id"],
                "status": "IN_TRANSIT",
                "pickup_otp_hash": run["pickup_otp_hash"],
                "delivery_pin_hash": run["delivery_pin_hash"],
                "proof_object_keys": [],
                "distance_km": distance_km,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            }
            transact_items.append(
                {
                    "Put": {
                        "TableName": self.settings.dynamodb_donations_table,
                        "Item": serialize_item(split_item),
                        "ConditionExpression": "attribute_not_exists(PK)",
                    }
                }
            )
        else:
            transact_items.append(
                {
                    "Update": {
                        "TableName": self.settings.dynamodb_donations_table,
                        "Key": serialize_item({"PK": run["PK"], "SK": "METADATA"}),
                        "UpdateExpression": (
                            "SET shelter_need_id = :tneed, shelter_org_id = :torg,"
                            " shelter_name = :tname,"
                            " GSI2PK = :gsi2pk, GSI2SK = :gsi2sk,"
                            " rerouted_from_need_id = :old_need,"
                            " surplus_quantity = :zero, #status = :in_transit,"
                            " distance_km = :dist,"
                            " version = version + :one, updated_at = :now"
                            " REMOVE suggested_reroute_need_id"
                        ),
                        "ConditionExpression": (
                            "version = :run_ver AND #status IN (:c, :t, :r)"
                        ),
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": serialize_item(
                            {
                                ":tneed": target_need["need_id"],
                                ":torg": target_need["organization_id"],
                                ":tname": target_need["shelter_name"],
                                ":gsi2pk": f"SHELTER_NEED#{target_need['need_id']}",
                                ":gsi2sk": f"IN_TRANSIT#{run['run_id']}",
                                ":old_need": old_need["need_id"],
                                ":zero": 0,
                                ":in_transit": "IN_TRANSIT",
                                ":dist": distance_km,
                                ":one": 1,
                                ":run_ver": int(run["version"]),
                                ":c": "CLAIMED",
                                ":t": "IN_TRANSIT",
                                ":r": "REROUTE_NEEDED",
                                ":now": now,
                            }
                        ),
                    }
                }
            )

        transact_items.append(
            {
                "Put": {
                    "TableName": self.settings.dynamodb_donations_table,
                    "Item": serialize_item(event_item),
                    "ConditionExpression": "attribute_not_exists(SK)",
                }
            }
        )

        try:
            self.client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError(
                    "Reroute conflicted with concurrent shelter need or run update."
                ) from exc
            raise translate_dynamodb_error(
                exc,
                operation="execute_reroute",
                default_message="Failed to execute atomic reroute.",
            ) from exc

        updated_primary = self.get_run(str(run["run_id"])) or run
        updated_split = self.get_run(split_run_id) if split_run_id else None
        return updated_primary, updated_split

    def verify_delivery(
        self,
        *,
        run: dict[str, Any],
        need: dict[str, Any],
        receiver_id: str,
        pin: str,
        actual_received_quantity: int,
        proof_object_keys: list[str],
        inspection_notes: str | None,
        discrepancy_reason: str | None,
    ) -> dict[str, Any]:
        if str(run["volunteer_id"]) == receiver_id:
            raise ForbiddenError("Assigned volunteer cannot self-confirm delivery.")
        if not hmac.compare_digest(
            hash_verification_code(pin), str(run["delivery_pin_hash"])
        ):
            raise ForbiddenError("Invalid delivery verification PIN.")

        now = utc_now()
        event_id = str(uuid.uuid4())
        claimed_qty = int(run["claimed_quantity"])
        next_fulfilled = int(need.get("fulfilled_quantity", 0)) + actual_received_quantity
        next_in_transit = max(0, int(need.get("in_transit_quantity", 0)) - claimed_qty)
        next_remaining = max(0, int(need["needed_quantity"]) - next_fulfilled - next_in_transit)
        is_fully_fulfilled = (
            next_remaining == 0
            and next_in_transit == 0
            and next_fulfilled >= int(need["needed_quantity"])
        )
        need_status = "FULFILLED" if is_fully_fulfilled else str(need["status"])
        city_lower = str(need.get("city", "delhi")).strip().lower()
        need_gsi2sk = f"{need_status}#{city_lower}#{need['need_id']}"

        event_item = _build_event_item(
            run_id=str(run["run_id"]),
            event_id=event_id,
            event_type="DELIVERY_VERIFIED",
            actor_id=receiver_id,
            detail=(
                f"Delivered {actual_received_quantity} items to {need['shelter_name']}"
                f" (proof files: {len(proof_object_keys)})."
            ),
            now=now,
        )

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": run["PK"], "SK": "METADATA"}),
                            "UpdateExpression": (
                                "SET #status = :delivered, delivered_quantity = :recv,"
                                " GSI2SK = :gsi2sk, proof_object_keys = :proofs,"
                                " inspection_notes = :notes, discrepancy_reason = :reason,"
                                " received_by = :receiver, delivered_at = :now,"
                                " version = version + :one, updated_at = :now"
                                " REMOVE shared_location"
                            ),
                            "ConditionExpression": "attribute_not_exists(delivered_at)",
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":delivered": "DELIVERED",
                                    ":recv": actual_received_quantity,
                                    ":gsi2sk": f"DELIVERED#{run['run_id']}",
                                    ":proofs": proof_object_keys,
                                    ":notes": inspection_notes or "",
                                    ":reason": discrepancy_reason or "",
                                    ":receiver": receiver_id,
                                    ":one": 1,
                                    ":now": now,
                                }
                            ),
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": need["PK"], "SK": need["SK"]}),
                            "UpdateExpression": (
                                "SET fulfilled_quantity = :fulfilled,"
                                " in_transit_quantity = :transit,"
                                " remaining_unclaimed_need = :rem,"
                                " #status = :nstatus, GSI2SK = :ngsi2sk,"
                                " version = version + :one, updated_at = :now"
                            ),
                            "ConditionExpression": "version = :need_ver",
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":fulfilled": next_fulfilled,
                                    ":transit": next_in_transit,
                                    ":rem": next_remaining,
                                    ":nstatus": need_status,
                                    ":ngsi2sk": need_gsi2sk,
                                    ":need_ver": int(need["version"]),
                                    ":one": 1,
                                    ":now": now,
                                }
                            ),
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item(
                                {
                                    "PK": f"ORG#{run['donation_org_id']}",
                                    "SK": f"DONATION#{run['donation_id']}",
                                }
                            ),
                            "UpdateExpression": (
                                "SET reserved_quantity = reserved_quantity - :claimed,"
                                " collected_quantity = if_not_exists(collected_quantity, :zero)"
                                " + :recv, updated_at = :now"
                            ),
                            "ConditionExpression": "reserved_quantity >= :claimed",
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":claimed": claimed_qty,
                                    ":recv": actual_received_quantity,
                                    ":zero": 0,
                                    ":now": now,
                                }
                            ),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(event_item),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError(
                    "Delivery conflicted with existing confirmation or shelter state."
                ) from exc
            raise translate_dynamodb_error(
                exc,
                operation="verify_delivery",
                default_message="Failed to verify delivery.",
            ) from exc

        updated = self.get_run(str(run["run_id"]))
        if updated is None:
            raise NotFoundError("Dispatch run not found after delivery update.")
        return updated

    def cancel_run(
        self,
        *,
        run: dict[str, Any],
        need: dict[str, Any],
        actor_id: str,
        reason: str,
    ) -> dict[str, Any]:
        """Atomically cancel an undelivered run and restore donation & shelter stock."""
        now = utc_now()
        event_id = str(uuid.uuid4())
        claimed_qty = int(run["claimed_quantity"])
        next_in_transit = max(0, int(need.get("in_transit_quantity", 0)) - claimed_qty)
        fulfilled = int(need.get("fulfilled_quantity", 0))
        needed_qty = int(need["needed_quantity"])
        next_rem = max(0, needed_qty - fulfilled - next_in_transit)
        need_status = "OPEN" if next_rem > 0 else str(need["status"])
        city_lower = str(need.get("city", "delhi")).strip().lower()
        need_gsi2sk = f"{need_status}#{city_lower}#{need['need_id']}"

        event_item = _build_event_item(
            run_id=str(run["run_id"]),
            event_id=event_id,
            event_type="RUN_CANCELLED",
            actor_id=actor_id,
            detail=f"Cancelled run {run['run_id']} ({claimed_qty} items released): {reason}",
            now=now,
        )

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": run["PK"], "SK": "METADATA"}),
                            "UpdateExpression": (
                                "SET #status = :cancelled, GSI2SK = :gsi2sk,"
                                " cancel_reason = :reason, surplus_quantity = :zero,"
                                " version = version + :one, updated_at = :now"
                                " REMOVE shared_location"
                            ),
                            "ConditionExpression": (
                                "attribute_not_exists(delivered_at)"
                                " AND #status IN (:c, :t, :r)"
                                " AND version = :run_ver"
                            ),
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":cancelled": "CANCELLED",
                                    ":gsi2sk": f"CANCELLED#{run['run_id']}",
                                    ":reason": reason,
                                    ":zero": 0,
                                    ":one": 1,
                                    ":c": "CLAIMED",
                                    ":t": "IN_TRANSIT",
                                    ":r": "REROUTE_NEEDED",
                                    ":run_ver": int(run["version"]),
                                    ":now": now,
                                }
                            ),
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item(
                                {
                                    "PK": f"ORG#{run['donation_org_id']}",
                                    "SK": f"DONATION#{run['donation_id']}",
                                }
                            ),
                            "UpdateExpression": (
                                "SET available_quantity = available_quantity + :qty,"
                                " reserved_quantity = reserved_quantity - :qty,"
                                " version = if_not_exists(version, :one) + :one,"
                                " updated_at = :now"
                            ),
                            "ConditionExpression": "reserved_quantity >= :qty",
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":qty": claimed_qty,
                                    ":one": 1,
                                    ":now": now,
                                }
                            ),
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": need["PK"], "SK": need["SK"]}),
                            "UpdateExpression": (
                                "SET in_transit_quantity = :transit,"
                                " remaining_unclaimed_need = :rem,"
                                " #status = :nstatus, GSI2SK = :ngsi2sk,"
                                " version = version + :one, updated_at = :now"
                            ),
                            "ConditionExpression": (
                                "in_transit_quantity >= :qty AND version = :need_ver"
                            ),
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":qty": claimed_qty,
                                    ":transit": next_in_transit,
                                    ":rem": next_rem,
                                    ":nstatus": need_status,
                                    ":ngsi2sk": need_gsi2sk,
                                    ":one": 1,
                                    ":need_ver": int(need["version"]),
                                    ":now": now,
                                }
                            ),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(event_item),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError(
                    "Run cannot be cancelled because it is already delivered or cancelled."
                ) from exc
            raise translate_dynamodb_error(
                exc,
                operation="cancel_run",
                default_message="Failed to cancel dispatch run.",
            ) from exc

        return self.get_run(str(run["run_id"])) or run


def _build_event_item(
    *,
    run_id: str,
    event_id: str,
    event_type: str,
    actor_id: str,
    detail: str,
    now: str,
) -> dict[str, Any]:
    return {
        "PK": f"RUN#{run_id}",
        "SK": f"EVENT#{now}#{event_id}",
        "GSI2PK": "DISPATCH_EVENT",
        "GSI2SK": f"{now}#{event_id}",
        "event_id": event_id,
        "run_id": run_id,
        "event_type": event_type,
        "actor_id": actor_id,
        "detail": detail,
        "created_at": now,
    }
