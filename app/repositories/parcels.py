from __future__ import annotations

import hashlib
import math
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, ExternalServiceError, NotFoundError
from app.db.dynamodb import (
    get_dynamodb_clients,
    is_conditional_check_failed,
    normalize_dynamodb_value,
    serialize_item,
)


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def qr_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


_GEOHASH32 = "0123456789bcdefghjkmnpqrstuvwxyz"


def geohash(latitude: float, longitude: float, precision: int = 5) -> str:
    lat_interval = [-90.0, 90.0]
    lon_interval = [-180.0, 180.0]
    geohash_value = ""
    bit = 0
    ch = 0
    is_even = True
    while len(geohash_value) < precision:
        if is_even:
            mid = (lon_interval[0] + lon_interval[1]) / 2
            if longitude > mid:
                ch |= 1 << (4 - bit)
                lon_interval[0] = mid
            else:
                lon_interval[1] = mid
        else:
            mid = (lat_interval[0] + lat_interval[1]) / 2
            if latitude > mid:
                ch |= 1 << (4 - bit)
                lat_interval[0] = mid
            else:
                lat_interval[1] = mid
        is_even = not is_even
        if bit < 4:
            bit += 1
        else:
            geohash_value += _GEOHASH32[ch]
            bit = 0
            ch = 0
    return geohash_value


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class ParcelsRepository:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client, self.resource = get_dynamodb_clients(self.settings)
        self.table = self.resource.Table(self.settings.dynamodb_donations_table)

    def create_offer(
        self,
        *,
        donation_id: str,
        donor_id: str,
        parcel_ids: list[str],
        latitude: float,
        longitude: float,
        radius_meters: int,
    ) -> dict[str, Any]:
        offer_id = str(uuid.uuid4())
        now = utc_now()
        offer = {
            "PK": f"DONATION#{donation_id}",
            "SK": f"OFFER#{offer_id}",
            "GSI1PK": f"OFFER#{offer_id}",
            "GSI1SK": "METADATA",
            "GSI2PK": f"GEO#{geohash(latitude, longitude)}",
            "GSI2SK": f"OFFER#{offer_id}",
            "offer_id": offer_id,
            "donation_id": donation_id,
            "donor_id": donor_id,
            "parcel_ids": parcel_ids,
            "latitude": latitude,
            "longitude": longitude,
            "radius_meters": radius_meters,
            "status": "OPEN",
            "created_at": now,
            "updated_at": now,
        }
        try:
            self.table.put_item(
                Item=normalize_dynamodb_value(offer),
                ConditionExpression="attribute_not_exists(SK)",
            )
        except ClientError as exc:
            raise ExternalServiceError("Failed to create nearby offer.") from exc
        return offer

    def nearby_offers(
        self, latitude: float, longitude: float, radius_meters: int
    ) -> list[dict[str, Any]]:
        prefix = geohash(latitude, longitude)
        resp = self.table.query(
            IndexName="GSI2",
            KeyConditionExpression=Key("GSI2PK").eq(f"GEO#{prefix}")
            & Key("GSI2SK").begins_with("OFFER#"),
        )
        items = []
        for item in resp.get("Items", []):
            distance = haversine_meters(
                latitude, longitude, float(item["latitude"]), float(item["longitude"])
            )
            if distance <= min(radius_meters, int(item.get("radius_meters", radius_meters))):
                items.append({**item, "distance_meters": round(distance)})
        return items

    def lock_offer(self, offer_id: str, user_id: str, lock_seconds: int = 180) -> dict[str, Any]:
        offer = self._get_offer(offer_id)
        if offer is None:
            raise NotFoundError("Offer not found.")
        now = datetime.now(UTC)
        now_iso = now.isoformat()
        locked_until = (now + timedelta(seconds=lock_seconds)).isoformat()
        try:
            resp = self.table.update_item(
                Key={"PK": offer["PK"], "SK": offer["SK"]},
                UpdateExpression=(
                    "SET #status = :locked, locked_by_user_id = :user,"
                    " locked_until = :until, updated_at = :now"
                ),
                ConditionExpression=(
                    "#status = :open OR "
                    "(#status = :locked AND "
                    "(attribute_not_exists(locked_until) OR locked_until < :now))"
                ),
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":open": "OPEN",
                    ":locked": "LOCKED",
                    ":user": user_id,
                    ":until": locked_until,
                    ":now": now_iso,
                },
                ReturnValues="ALL_NEW",
            )
            return resp["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Offer is currently locked by another volunteer.") from exc
            raise ExternalServiceError("Failed to lock nearby offer.") from exc

    def _get_offer(self, offer_id: str) -> dict[str, Any] | None:
        resp = self.table.query(
            IndexName="GSI1",
            KeyConditionExpression=Key("GSI1PK").eq(f"OFFER#{offer_id}")
            & Key("GSI1SK").eq("METADATA"),
            Limit=1,
        )
        items = resp.get("Items", [])
        return items[0] if items else None

    def confirm_offer(self, offer_id: str, user_id: str) -> dict[str, Any]:
        offer = self._get_offer(offer_id)
        if offer is None:
            raise NotFoundError("Offer not found.")
        if offer.get("status") != "LOCKED" or offer.get("locked_by_user_id") != user_id:
            raise ConflictError("Offer is not locked for this volunteer.")
        if datetime.fromisoformat(str(offer["locked_until"])) <= datetime.now(UTC):
            raise ConflictError("Offer lock has expired.")
        now = utc_now()
        claim_id = str(uuid.uuid4())
        claim = {
            "PK": f"DONATION#{offer['donation_id']}",
            "SK": f"CLAIM#{claim_id}",
            "claim_id": claim_id,
            "volunteer_id": user_id,
            "donor_id": offer["donor_id"],
            "donation_id": offer["donation_id"],
            "parcel_ids": offer["parcel_ids"],
            "status": "ACTIVE",
            "created_at": now,
            "updated_at": now,
        }
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(claim),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item({"PK": offer["PK"], "SK": offer["SK"]}),
                            "UpdateExpression": (
                                "SET #status = :claimed, claimed_by_user_id = :user,"
                                " claim_id = :claim, updated_at = :now"
                            ),
                            "ConditionExpression": (
                                "#status = :locked AND locked_by_user_id = :user "
                                "AND locked_until > :now"
                            ),
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":claimed": "CLAIMED",
                                    ":locked": "LOCKED",
                                    ":user": user_id,
                                    ":claim": claim["claim_id"],
                                    ":now": now,
                                }
                            ),
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Offer changed while it was being confirmed.") from exc
            raise ExternalServiceError("Failed to confirm nearby offer.") from exc
        return claim

    def create_parcel(
        self, donation: dict[str, Any], item_type: str, committed_quantity: int, size: str | None
    ) -> tuple[dict[str, Any], str]:
        parcel_id = str(uuid.uuid4())
        token = secrets.token_urlsafe(32)
        now = utc_now()
        parcel = {
            "PK": f"DONATION#{donation['donation_id']}",
            "SK": f"PARCEL#{parcel_id}",
            "GSI1PK": f"QR#{qr_hash(token)}",
            "GSI1SK": f"PARCEL#{parcel_id}",
            "GSI2PK": f"PARCEL#{parcel_id}",
            "GSI2SK": "METADATA",
            "parcel_id": parcel_id,
            "donation_id": donation["donation_id"],
            "donor_id": donation["donor_id"],
            "item_type": item_type,
            "size": size,
            "committed_quantity": committed_quantity,
            "status": "CREATED",
            "qr_token_hash": qr_hash(token),
            "created_at": now,
            "updated_at": now,
        }
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item(
                                {
                                    "PK": f"ORG#{donation['organization_id']}",
                                    "SK": f"DONATION#{donation['donation_id']}",
                                }
                            ),
                            "UpdateExpression": (
                                "SET available_quantity = available_quantity - :qty,"
                                " reserved_quantity = if_not_exists(reserved_quantity, :zero)"
                                " + :qty, updated_at = :now"
                            ),
                            "ConditionExpression": (
                                "#status = :available AND available_quantity >= :qty"
                            ),
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":qty": committed_quantity,
                                    ":zero": 0,
                                    ":available": "AVAILABLE",
                                    ":now": now,
                                }
                            ),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(parcel),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError(
                    "Insufficient available donation quantity to create parcel."
                ) from exc
            raise ExternalServiceError("Failed to create parcel.") from exc
        return parcel, token

    def get_parcel(self, parcel_id: str) -> dict[str, Any] | None:
        resp = self.table.query(
            IndexName="GSI2",
            KeyConditionExpression=Key("GSI2PK").eq(f"PARCEL#{parcel_id}")
            & Key("GSI2SK").eq("METADATA"),
            Limit=1,
        )
        items = resp.get("Items", [])
        return items[0] if items else None

    def resolve_qr(self, token: str) -> dict[str, Any] | None:
        resp = self.table.query(
            IndexName="GSI1",
            KeyConditionExpression=Key("GSI1PK").eq(f"QR#{qr_hash(token)}")
            & Key("GSI1SK").begins_with("PARCEL#"),
            Limit=1,
        )
        items = resp.get("Items", [])
        return items[0] if items else None

    def list_donation_parcels(self, donation_id: str) -> list[dict[str, Any]]:
        resp = self.table.query(
            KeyConditionExpression=Key("PK").eq(f"DONATION#{donation_id}")
            & Key("SK").begins_with("PARCEL#")
        )
        return resp.get("Items", [])

    def create_claim(
        self,
        *,
        donation: dict[str, Any],
        volunteer_id: str,
        collection_point_id: str,
        shelter_id: str,
        parcel_ids: list[str],
    ) -> dict[str, Any]:
        claim_id = str(uuid.uuid4())
        now = utc_now()
        claim = {
            "PK": f"DONATION#{donation['donation_id']}",
            "SK": f"CLAIM#{claim_id}",
            "claim_id": claim_id,
            "volunteer_id": volunteer_id,
            "donor_id": donation["donor_id"],
            "donation_id": donation["donation_id"],
            "collection_point_id": collection_point_id,
            "shelter_id": shelter_id,
            "parcel_ids": parcel_ids,
            "status": "ACTIVE",
            "created_at": now,
            "updated_at": now,
        }
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(claim),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                    *[
                        {
                            "Update": {
                                "TableName": self.settings.dynamodb_donations_table,
                                "Key": serialize_item(
                                    {
                                        "PK": f"DONATION#{donation['donation_id']}",
                                        "SK": f"PARCEL#{parcel_id}",
                                    }
                                ),
                                "UpdateExpression": (
                                    "SET #status = :assigned, claim_id = :claim,"
                                    " volunteer_id = :volunteer, shelter_id = :shelter,"
                                    " updated_at = :now"
                                ),
                                "ConditionExpression": "#status = :created",
                                "ExpressionAttributeNames": {"#status": "status"},
                                "ExpressionAttributeValues": serialize_item(
                                    {
                                        ":created": "CREATED",
                                        ":assigned": "ASSIGNED",
                                        ":claim": claim_id,
                                        ":volunteer": volunteer_id,
                                        ":shelter": shelter_id,
                                        ":now": now,
                                    }
                                ),
                            }
                        }
                        for parcel_id in parcel_ids
                    ],
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Parcel assignment conflicted with parcel state.") from exc
            raise ExternalServiceError("Failed to create pickup claim.") from exc
        return claim

    def verify_pickup(
        self,
        *,
        parcel: dict[str, Any],
        claim: dict[str, Any],
        volunteer_id: str,
        actual_quantity: int,
        seal_code: str | None,
        inspection_details: str | None,
        discrepancy_reason: str | None,
    ) -> dict[str, Any]:
        if parcel["parcel_id"] not in claim["parcel_ids"] or claim["volunteer_id"] != volunteer_id:
            raise ConflictError("Parcel is not assigned to this volunteer.")
        if parcel.get("status") not in {"ASSIGNED", "CREATED"}:
            raise ConflictError("Parcel is not eligible for pickup.")
        if actual_quantity == 0:
            raise ConflictError("Zero quantity cannot be verified as collected.")
        now = utc_now()
        committed = int(parcel["committed_quantity"])
        discrepant = actual_quantity != committed
        status = "COLLECTED_WITH_DISCREPANCY" if discrepant else "COLLECTED"
        event_id = str(uuid.uuid4())
        event = {
            "PK": f"PARCEL#{parcel['parcel_id']}",
            "SK": f"EVENT#{now}#{event_id}",
            "event_id": event_id,
            "parcel_id": parcel["parcel_id"],
            "donation_id": parcel["donation_id"],
            "claim_id": parcel.get("claim_id"),
            "event_type": "PICKUP_DISCREPANCY" if discrepant else "PICKUP_VERIFIED",
            "actor_id": volunteer_id,
            "actor_role": "VOLUNTEER",
            "timestamp": now,
            "committed_quantity": committed,
            "actual_quantity": actual_quantity,
            "discrepancy_reason": discrepancy_reason,
        }
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item(
                                {
                                    "PK": f"DONATION#{parcel['donation_id']}",
                                    "SK": f"PARCEL#{parcel['parcel_id']}",
                                }
                            ),
                            "UpdateExpression": (
                                "SET #status = :status, collected_quantity = :actual,"
                                " quantity_discrepancy = :difference, collected_at = :now,"
                                " collected_by = :volunteer, seal_code = :seal,"
                                " inspection_details = :details, updated_at = :now"
                            ),
                            "ConditionExpression": "#status IN (:assigned, :created)",
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":status": status,
                                    ":assigned": "ASSIGNED",
                                    ":created": "CREATED",
                                    ":actual": actual_quantity,
                                    ":difference": actual_quantity - committed,
                                    ":now": now,
                                    ":volunteer": volunteer_id,
                                    ":seal": seal_code or "",
                                    ":details": inspection_details or "",
                                }
                            ),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(event),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Parcel pickup has already changed.") from exc
            raise ExternalServiceError("Failed to verify parcel pickup.") from exc
        return {
            **parcel,
            "status": status,
            "collected_quantity": actual_quantity,
            "collected_at": now,
        }

    def get_claim(self, donation_id: str, claim_id: str) -> dict[str, Any] | None:
        resp = self.table.get_item(
            Key={"PK": f"DONATION#{donation_id}", "SK": f"CLAIM#{claim_id}"}
        )
        return resp.get("Item")

    def verify_delivery(
        self,
        *,
        parcel: dict[str, Any],
        receiver_id: str,
        actual_quantity: int,
        inspection_notes: str | None,
        discrepancy_reason: str | None,
    ) -> dict[str, Any]:
        if parcel.get("delivered_at"):
            raise ConflictError("Parcel has already been delivered.")
        if actual_quantity == 0:
            raise ConflictError("Zero quantity cannot be verified as delivered.")
        now = utc_now()
        collected = int(parcel.get("collected_quantity", 0))
        discrepant = actual_quantity != collected
        status = "DELIVERED_WITH_DISCREPANCY" if discrepant else "DELIVERED"
        event_id = str(uuid.uuid4())
        event = {
            "PK": f"PARCEL#{parcel['parcel_id']}",
            "SK": f"EVENT#{now}#{event_id}",
            "event_id": event_id,
            "parcel_id": parcel["parcel_id"],
            "donation_id": parcel["donation_id"],
            "claim_id": parcel.get("claim_id"),
            "event_type": "DELIVERY_DISCREPANCY" if discrepant else "DELIVERY_VERIFIED",
            "actor_id": receiver_id,
            "actor_role": "SHELTER_RECEIVER",
            "timestamp": now,
            "collected_quantity": collected,
            "actual_received_quantity": actual_quantity,
            "discrepancy_reason": discrepancy_reason,
        }
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Key": serialize_item(
                                {
                                    "PK": f"DONATION#{parcel['donation_id']}",
                                    "SK": f"PARCEL#{parcel['parcel_id']}",
                                }
                            ),
                            "UpdateExpression": (
                                "SET #status = :status, received_quantity = :actual,"
                                " delivery_discrepancy = :difference, delivered_at = :now,"
                                " received_by = :receiver, inspection_notes = :notes,"
                                " updated_at = :now"
                            ),
                            "ConditionExpression": "attribute_not_exists(delivered_at)",
                            "ExpressionAttributeNames": {"#status": "status"},
                            "ExpressionAttributeValues": serialize_item(
                                {
                                    ":status": status,
                                    ":actual": actual_quantity,
                                    ":difference": actual_quantity - collected,
                                    ":now": now,
                                    ":receiver": receiver_id,
                                    ":notes": inspection_notes or "",
                                }
                            ),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.settings.dynamodb_donations_table,
                            "Item": serialize_item(event),
                            "ConditionExpression": "attribute_not_exists(SK)",
                        }
                    },
                ]
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Parcel delivery has already changed.") from exc
            raise ExternalServiceError("Failed to verify parcel delivery.") from exc
        return {
            **parcel,
            "status": status,
            "received_quantity": actual_quantity,
            "delivered_at": now,
        }
