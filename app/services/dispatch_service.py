"""Business logic for blanket relief dispatch, geo/cold-wave matching, rerouting, and proofs."""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.logging import get_logger
from app.db.dynamodb import get_aws_service_client
from app.repositories.dispatch import DispatchRepository, compute_cold_wave_severity
from app.repositories.organizations import OrganizationsRepository
from app.repositories.sprint2 import DonationsRepository
from app.schemas.dispatch import (
    VEHICLE_CAPACITY_MAP,
    DispatchClaimRequest,
    DispatchClaimResponse,
    DispatchEventResponse,
    DispatchMatchResponse,
    DispatchRoutePointResponse,
    DispatchRouteResponse,
    DispatchRunResponse,
    DispatchTrackingMemberResponse,
    PresignProofRequest,
    PresignProofResponse,
    RunCancelRequest,
    RunDeliveryVerifyRequest,
    RunPickupVerifyRequest,
    RunRerouteRequest,
    RunRerouteResponse,
    ShelterNeedAdjustmentResponse,
    ShelterNeedCreateRequest,
    ShelterNeedResponse,
    ShelterNeedUpdateRequest,
    VehicleType,
    WeatherSyncRequest,
    WeatherSyncResponse,
)

logger = get_logger(__name__)

_CONTENT_TYPE_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

_CATEGORY_TO_DONATION = {
    "HEAVY_BLANKETS": {"CLOTHING", "HOUSEHOLD", "OTHER"},
    "THERMAL_JACKETS": {"CLOTHING", "OTHER"},
    "KIDS_WOOLENS": {"CLOTHING", "OTHER"},
    "SHAWLS_GLOVES": {"CLOTHING", "OTHER"},
    "CLOTHING": {"CLOTHING", "HOUSEHOLD", "OTHER"},
}


def haversine_km(
    lat1: float | None,
    lng1: float | None,
    lat2: float | None,
    lng2: float | None,
) -> float | None:
    """Compute great-circle distance in kilometers if both endpoints have coordinates."""
    if lat1 is None or lng1 is None or lat2 is None or lng2 is None:
        return None
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return round(2 * radius_km * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def _opt_float(value: Any) -> float | None:
    return float(value) if value is not None else None


class DispatchService:
    """Coordinates shelter needs, atomic partial claims, rerouting, weather triage, and S3."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.repo = DispatchRepository(self.settings)
        self.donations = DonationsRepository(self.settings)
        self.orgs = OrganizationsRepository(self.settings)

    @staticmethod
    def need_response(item: dict[str, Any]) -> ShelterNeedResponse:
        return ShelterNeedResponse(
            need_id=str(item["need_id"]),
            organization_id=str(item["organization_id"]),
            shelter_name=str(item["shelter_name"]),
            city=str(item["city"]),
            state=item.get("state"),
            item_category=str(item["item_category"]),
            needed_quantity=int(item["needed_quantity"]),
            in_transit_quantity=int(item.get("in_transit_quantity", 0)),
            fulfilled_quantity=int(item.get("fulfilled_quantity", 0)),
            remaining_unclaimed_need=int(item.get("remaining_unclaimed_need", 0)),
            min_temp_c=float(item.get("min_temp_c", 9.5)),
            severity=str(item.get("severity", "NORMAL")),
            lat=_opt_float(item.get("lat")),
            lng=_opt_float(item.get("lng")),
            contact_hint=item.get("contact_hint"),
            version=int(item.get("version", 1)),
            status=str(item["status"]),
            created_at=str(item["created_at"]),
            updated_at=str(item["updated_at"]),
        )

    @staticmethod
    def run_response(item: dict[str, Any]) -> DispatchRunResponse:
        return DispatchRunResponse(
            run_id=str(item["run_id"]),
            donation_id=str(item["donation_id"]),
            donation_org_id=str(item["donation_org_id"]),
            shelter_need_id=str(item["shelter_need_id"]),
            shelter_org_id=str(item["shelter_org_id"]),
            shelter_name=str(item["shelter_name"]),
            volunteer_id=str(item["volunteer_id"]),
            vehicle_type=str(item["vehicle_type"]),
            claimed_quantity=int(item["claimed_quantity"]),
            collected_quantity=(
                int(item["collected_quantity"])
                if item.get("collected_quantity") is not None
                else None
            ),
            delivered_quantity=(
                int(item["delivered_quantity"])
                if item.get("delivered_quantity") is not None
                else None
            ),
            surplus_quantity=int(item.get("surplus_quantity", 0)),
            suggested_reroute_need_id=item.get("suggested_reroute_need_id"),
            rerouted_from_need_id=item.get("rerouted_from_need_id"),
            status=str(item["status"]),
            proof_object_keys=list(item.get("proof_object_keys") or []),
            discrepancy_reason=item.get("discrepancy_reason") or None,
            cancel_reason=item.get("cancel_reason") or None,
            distance_km=_opt_float(item.get("distance_km")),
            version=int(item.get("version", 1)),
            created_at=str(item["created_at"]),
            updated_at=str(item["updated_at"]),
            delivered_at=item.get("delivered_at"),
        )

    @staticmethod
    def event_response(item: dict[str, Any]) -> DispatchEventResponse:
        return DispatchEventResponse(
            event_id=str(item["event_id"]),
            run_id=str(item["run_id"]),
            event_type=str(item["event_type"]),
            actor_id=str(item["actor_id"]),
            detail=str(item["detail"]),
            created_at=str(item["created_at"]),
        )

    def _emit_notification(self, event_type: str, payload: dict[str, Any]) -> None:
        """Send operational alert to NotificationsQueue when configured."""
        queue_url = self.settings.sqs_notifications_queue_url
        if not queue_url:
            return
        sqs = get_aws_service_client("sqs", self.settings)
        body = json.dumps({"event_type": event_type, "payload": payload})
        try:
            sqs.send_message(QueueUrl=queue_url, MessageBody=body)
        except ClientError as exc:
            # Async notifications must not break committed DynamoDB dispatch writes.
            logger.warning(
                "SQS notification publish failed",
                extra={
                    "extra_fields": {
                        "event_type": event_type,
                        "error_code": exc.response["Error"]["Code"],
                    }
                },
            )

    def create_shelter_need(
        self,
        organization_id: str,
        user_id: str,
        payload: ShelterNeedCreateRequest,
    ) -> ShelterNeedResponse:
        org = self.orgs.get_organization_by_id(organization_id)
        if org is None:
            raise NotFoundError("Organization not found.")
        if org.get("organization_type") != "SHELTER":
            raise ConflictError("Only SHELTER organizations may register shelter needs.")
        record = self.repo.create_shelter_need(
            organization=org,
            created_by=user_id,
            title=payload.title,
            item_category=payload.item_category.value,
            needed_quantity=payload.needed_quantity,
            min_temp_c=payload.min_temp_c,
            lat=payload.lat,
            lng=payload.lng,
            contact_hint=payload.contact_hint,
        )
        return self.need_response(record)

    def list_shelter_needs(
        self,
        *,
        status: str | None = "OPEN",
        city: str | None = None,
        limit: int = 50,
    ) -> list[ShelterNeedResponse]:
        items = self.repo.list_shelter_needs(status=status, city=city, limit=limit)
        items.sort(
            key=lambda i: (
                float(i.get("min_temp_c", 9.5)),
                -int(i.get("remaining_unclaimed_need", 0)),
            )
        )
        return [self.need_response(item) for item in items]

    def claim_pool_run(
        self,
        volunteer_id: str,
        payload: DispatchClaimRequest,
    ) -> DispatchClaimResponse:
        vehicle_cap = VEHICLE_CAPACITY_MAP[payload.vehicle_type]
        if payload.quantity > vehicle_cap:
            raise BadRequestError(
                f"Requested quantity {payload.quantity} exceeds {payload.vehicle_type.value}"
                f" capacity ({vehicle_cap})."
            )

        donation = self.donations.get_by_id(payload.donation_id)
        if donation is None:
            raise NotFoundError("Donation not found.")
        need = self.repo.get_shelter_need(payload.shelter_need_id)
        if need is None:
            raise NotFoundError("Shelter need not found.")

        dist_km = haversine_km(
            _opt_float(donation.get("lat")),
            _opt_float(donation.get("lng")),
            _opt_float(need.get("lat")),
            _opt_float(need.get("lng")),
        )
        run, otp, pin = self.repo.atomic_claim_run(
            donation=donation,
            need=need,
            volunteer_id=volunteer_id,
            quantity=payload.quantity,
            vehicle_type=payload.vehicle_type.value,
            distance_km=dist_km,
            expected_donation_version=payload.expected_donation_version,
            expected_need_version=payload.expected_need_version,
        )
        self._emit_notification(
            "CLAIM_COMMITTED",
            {
                "run_id": run["run_id"],
                "donation_id": donation["donation_id"],
                "shelter_need_id": need["need_id"],
                "quantity": payload.quantity,
            },
        )
        return DispatchClaimResponse(
            run=self.run_response(run),
            pickup_otp=otp,
            delivery_pin=pin,
        )

    def _find_best_fallback_need(
        self,
        excluded_need_id: str,
        source_need: dict[str, Any],
        min_needed: int = 1,
    ) -> dict[str, Any] | None:
        candidates = [
            n
            for n in self.repo.list_shelter_needs(status="OPEN", limit=50)
            if str(n["need_id"]) != excluded_need_id
            and int(n.get("remaining_unclaimed_need", 0)) >= min_needed
        ]
        if not candidates:
            return None

        def _score(n: dict[str, Any]) -> tuple[float, int]:
            dist = haversine_km(
                _opt_float(source_need.get("lat")),
                _opt_float(source_need.get("lng")),
                _opt_float(n.get("lat")),
                _opt_float(n.get("lng")),
            )
            urgency = 0.0 if n.get("severity") == "CRITICAL" else (
                2.0 if n.get("severity") == "HIGH" else 5.0
            )
            return (
                (dist if dist is not None else 10.0) + urgency,
                -int(n.get("remaining_unclaimed_need", 0)),
            )

        candidates.sort(key=_score)
        return candidates[0]

    def adjust_shelter_need(
        self,
        organization_id: str,
        need_id: str,
        actor_id: str,
        payload: ShelterNeedUpdateRequest,
    ) -> ShelterNeedAdjustmentResponse:
        need = self.repo.get_shelter_need(need_id)
        if need is None or need.get("organization_id") != organization_id:
            raise NotFoundError("Shelter need not found in this organization.")

        fulfilled = int(need.get("fulfilled_quantity", 0))
        in_transit = int(need.get("in_transit_quantity", 0))
        needed_qty = payload.needed_quantity
        next_remaining = max(0, needed_qty - fulfilled - in_transit)
        surplus = max(0, fulfilled + in_transit - needed_qty)

        min_temp = (
            payload.min_temp_c
            if payload.min_temp_c is not None
            else float(need.get("min_temp_c", 9.5))
        )
        severity = compute_cold_wave_severity(min_temp, self.settings)
        next_status = "FULFILLED" if needed_qty <= fulfilled and in_transit == 0 else "OPEN"

        updated_need = self.repo.update_shelter_need_metrics(
            need=need,
            needed_quantity=needed_qty,
            remaining_unclaimed_need=next_remaining,
            status=next_status,
            min_temp_c=min_temp,
            severity=severity,
            expected_version=payload.expected_version or int(need["version"]),
        )

        flagged_runs: list[DispatchRunResponse] = []
        if surplus > 0:
            active_runs = [
                r
                for r in self.repo.list_runs_for_shelter_need(need_id)
                if r.get("status") in {"CLAIMED", "IN_TRANSIT"}
            ]
            unallocated_surplus = surplus
            for run in active_runs:
                if unallocated_surplus <= 0:
                    break
                run_surplus = min(unallocated_surplus, int(run["claimed_quantity"]))
                fallback = self._find_best_fallback_need(
                    excluded_need_id=need_id,
                    source_need=updated_need,
                    min_needed=1,
                )
                flagged = self.repo.flag_run_for_reroute(
                    run=run,
                    surplus_quantity=run_surplus,
                    suggested_need_id=str(fallback["need_id"]) if fallback else None,
                    actor_id=actor_id,
                )
                flagged_runs.append(self.run_response(flagged))
                unallocated_surplus -= run_surplus
                self._emit_notification(
                    "MIDROUTE_REROUTE_ALERT",
                    {
                        "run_id": flagged["run_id"],
                        "volunteer_id": flagged["volunteer_id"],
                        "shelter_need_id": need_id,
                        "surplus_quantity": run_surplus,
                        "suggested_need_id": flagged.get("suggested_reroute_need_id"),
                        "reason": payload.reason or "Walk-in donation reduced shelter demand",
                    },
                )

        return ShelterNeedAdjustmentResponse(
            need=self.need_response(updated_need),
            surplus_detected=surplus,
            flagged_runs=flagged_runs,
        )

    def verify_run_pickup(
        self,
        run_id: str,
        user_id: str,
        payload: RunPickupVerifyRequest,
    ) -> DispatchRunResponse:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")
        updated = self.repo.verify_pickup(
            run=run,
            volunteer_id=user_id,
            otp=payload.otp,
            actual_quantity=payload.actual_quantity,
            discrepancy_reason=payload.discrepancy_reason,
        )
        return self.run_response(updated)

    def reroute_run(
        self,
        run_id: str,
        user_id: str,
        payload: RunRerouteRequest,
    ) -> RunRerouteResponse:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")
        if str(run["volunteer_id"]) != user_id:
            raise ForbiddenError("Only the assigned volunteer can confirm a mid-route reroute.")
        if run.get("status") not in {"CLAIMED", "IN_TRANSIT", "REROUTE_NEEDED"}:
            raise ConflictError("Completed or cancelled runs cannot be rerouted.")

        old_need = self.repo.get_shelter_need(str(run["shelter_need_id"]))
        if old_need is None:
            raise NotFoundError("Original shelter need not found.")

        claimed_qty = int(run["claimed_quantity"])
        reroute_qty = payload.split_quantity or claimed_qty
        if reroute_qty > claimed_qty:
            raise BadRequestError("split_quantity cannot exceed claimed_quantity.")

        target_id = payload.target_shelter_need_id or run.get("suggested_reroute_need_id")
        if target_id:
            target_need = self.repo.get_shelter_need(str(target_id))
        else:
            target_need = self._find_best_fallback_need(
                excluded_need_id=str(old_need["need_id"]),
                source_need=old_need,
                min_needed=reroute_qty,
            )
        if target_need is None:
            raise NotFoundError("No eligible destination shelter need found for rerouting.")
        if str(target_need["need_id"]) == str(old_need["need_id"]):
            raise BadRequestError("Target shelter need must differ from the current destination.")

        dist_km = haversine_km(
            _opt_float(old_need.get("lat")),
            _opt_float(old_need.get("lng")),
            _opt_float(target_need.get("lat")),
            _opt_float(target_need.get("lng")),
        )
        primary_run, split_run = self.repo.execute_reroute(
            run=run,
            old_need=old_need,
            target_need=target_need,
            reroute_quantity=reroute_qty,
            actor_id=user_id,
            distance_km=dist_km,
        )
        refreshed_target = self.repo.get_shelter_need(str(target_need["need_id"])) or target_need
        self._emit_notification(
            "REROUTE_EXECUTED",
            {
                "run_id": primary_run["run_id"],
                "from_shelter_need_id": old_need["need_id"],
                "to_shelter_need_id": target_need["need_id"],
                "quantity": reroute_qty,
            },
        )
        return RunRerouteResponse(
            primary_run=self.run_response(primary_run),
            split_run=self.run_response(split_run) if split_run else None,
            rerouted_quantity=reroute_qty,
            target_shelter_need=self.need_response(refreshed_target),
        )

    def presign_proof_upload(
        self,
        user_id: str,
        payload: PresignProofRequest,
    ) -> PresignProofResponse:
        bucket = self.settings.s3_media_bucket
        if not bucket:
            raise ServiceUnavailableError("Media S3 bucket is not configured.")
        run = self.repo.get_run(payload.run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")

        is_volunteer = str(run["volunteer_id"]) == user_id
        membership = self.orgs.get_membership(
            organization_id=str(run["shelter_org_id"]),
            user_id=user_id,
        )
        is_receiver = bool(membership and membership.get("membership_status") == "ACTIVE")
        if not (is_volunteer or is_receiver):
            raise ForbiddenError("Only the volunteer or destination shelter member may upload.")

        ext = _CONTENT_TYPE_EXTENSIONS[payload.content_type]
        object_key = f"proofs/{payload.run_id}/{user_id}/{uuid.uuid4()}.{ext}"
        expires_in = 300
        s3 = get_aws_service_client("s3", self.settings)
        upload_url = s3.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": bucket,
                "Key": object_key,
                "ContentType": payload.content_type,
                "ServerSideEncryption": "AES256",
            },
            ExpiresIn=expires_in,
        )
        return PresignProofResponse(
            upload_url=upload_url,
            object_key=object_key,
            bucket=bucket,
            expires_in_seconds=expires_in,
            required_headers={
                "Content-Type": payload.content_type,
                "x-amz-server-side-encryption": "AES256",
            },
        )

    def verify_run_delivery(
        self,
        run_id: str,
        receiver_id: str,
        payload: RunDeliveryVerifyRequest,
    ) -> DispatchRunResponse:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")

        membership = self.orgs.get_membership(
            organization_id=str(run["shelter_org_id"]),
            user_id=receiver_id,
        )
        if not membership or membership.get("membership_status") != "ACTIVE":
            raise ForbiddenError("Receiver is not an active member of the destination shelter.")

        expected_prefix = f"proofs/{run_id}/"
        for key in payload.proof_object_keys:
            if ".." in key or not key.startswith(expected_prefix):
                raise BadRequestError("Invalid proof object key scope for this run.")

        need = self.repo.get_shelter_need(str(run["shelter_need_id"]))
        if need is None:
            raise NotFoundError("Destination shelter need not found.")

        updated = self.repo.verify_delivery(
            run=run,
            need=need,
            receiver_id=receiver_id,
            pin=payload.pin,
            actual_received_quantity=payload.actual_received_quantity,
            proof_object_keys=payload.proof_object_keys,
            inspection_notes=payload.inspection_notes,
            discrepancy_reason=payload.discrepancy_reason,
        )
        self._emit_notification(
            "DELIVERY_VERIFIED",
            {
                "run_id": run_id,
                "shelter_need_id": need["need_id"],
                "delivered_quantity": payload.actual_received_quantity,
                "volunteer_id": run["volunteer_id"],
            },
        )
        return self.run_response(updated)

    def list_my_runs(self, user_id: str) -> list[DispatchRunResponse]:
        return [self.run_response(r) for r in self.repo.list_runs_for_volunteer(user_id)]

    def list_needs_for_org(self, organization_id: str) -> list[ShelterNeedResponse]:
        org = self.orgs.get_organization_by_id(organization_id)
        if org is None:
            raise NotFoundError("Organization not found.")
        items = self.repo.list_shelter_needs_for_org(organization_id)
        items.sort(key=lambda i: (str(i.get("status", "")), str(i.get("created_at", ""))))
        return [self.need_response(i) for i in items]

    def list_incoming_runs_for_shelter(
        self,
        organization_id: str,
        user_id: str,
    ) -> list[DispatchRunResponse]:
        org = self.orgs.get_organization_by_id(organization_id)
        if org is None:
            raise NotFoundError("Organization not found.")
        membership = self.orgs.get_membership(
            organization_id=organization_id, user_id=user_id
        )
        if not membership or membership.get("membership_status") != "ACTIVE":
            raise ForbiddenError("Active organization membership is required.")
        needs = self.repo.list_shelter_needs_for_org(organization_id)
        runs: list[dict[str, Any]] = []
        for need in needs:
            runs.extend(self.repo.list_runs_for_shelter_need(str(need["need_id"])))
        runs.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
        return [self.run_response(r) for r in runs]

    def get_run_for_actor(self, run_id: str, user_id: str) -> DispatchRunResponse:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")
        if str(run["volunteer_id"]) == user_id:
            return self.run_response(run)
        for org_key in ("shelter_org_id", "donation_org_id"):
            membership = self.orgs.get_membership(
                organization_id=str(run[org_key]), user_id=user_id
            )
            if membership and membership.get("membership_status") == "ACTIVE":
                return self.run_response(run)
        raise ForbiddenError("You do not have access to this dispatch run.")

    def get_run_route(self, run_id: str, user_id: str) -> DispatchRouteResponse:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")
        if str(run["volunteer_id"]) != user_id:
            self._require_tracking_group_access(run, user_id)

        donation = self.donations.get_by_id(str(run["donation_id"]))
        if donation is None:
            raise NotFoundError("Pickup donation not found.")
        destination = self.repo.get_shelter_need(str(run["shelter_need_id"]))
        if destination is None:
            raise NotFoundError("Delivery destination not found.")

        def point(
            item: dict[str, Any], label_key: str, city_key: str
        ) -> DispatchRoutePointResponse:
            return DispatchRoutePointResponse(
                label=str(item.get(label_key) or "Location"),
                city=str(item.get(city_key) or ""),
                lat=_opt_float(item.get("lat")),
                lng=_opt_float(item.get("lng")),
            )

        suggested_id = run.get("suggested_reroute_need_id")
        suggested = (
            self.repo.get_shelter_need(str(suggested_id)) if suggested_id else None
        )
        previous_id = run.get("rerouted_from_need_id")
        previous = self.repo.get_shelter_need(str(previous_id)) if previous_id else None

        return DispatchRouteResponse(
            run_id=run_id,
            pickup=point(donation, "title", "pickup_city"),
            destination=point(destination, "shelter_name", "city"),
            suggested_destination=(
                point(suggested, "shelter_name", "city") if suggested else None
            ),
            previous_destination=(
                point(previous, "shelter_name", "city") if previous else None
            ),
        )

    def _require_tracking_group_access(
        self, run: dict[str, Any], user_id: str
    ) -> None:
        if run.get("status") not in {"IN_TRANSIT", "REROUTE_NEEDED"}:
            raise ForbiddenError("Route locations are only shared for active runs.")
        own_runs = self.repo.list_runs_for_volunteer(user_id)
        if not any(
            candidate.get("status") in {"IN_TRANSIT", "REROUTE_NEEDED"}
            and candidate.get("donation_id") == run.get("donation_id")
            and candidate.get("shelter_need_id") == run.get("shelter_need_id")
            for candidate in own_runs
        ):
            raise ForbiddenError("You are not part of this active campaign group.")

    def get_tracking_group(
        self, run_id: str, user_id: str
    ) -> list[DispatchTrackingMemberResponse]:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")
        self._require_tracking_group_access(run, user_id)

        group_runs = self.repo.list_active_runs_for_campaign(
            str(run["shelter_need_id"]), str(run["donation_id"])
        )
        now = datetime.now(UTC)
        members: list[DispatchTrackingMemberResponse] = []
        for member in group_runs:
            shared_location = member.get("shared_location") or {}
            updated_at = shared_location.get("updated_at")
            if updated_at:
                try:
                    location_age = now - datetime.fromisoformat(str(updated_at))
                    if location_age.total_seconds() > 120:
                        shared_location = {}
                except ValueError:
                    shared_location = {}
            members.append(
                DispatchTrackingMemberResponse(
                    run_id=str(member["run_id"]),
                    shelter_name=str(member["shelter_name"]),
                    status=str(member["status"]),
                    vehicle_type=str(member["vehicle_type"]),
                    claimed_quantity=int(member["claimed_quantity"]),
                    surplus_quantity=int(member.get("surplus_quantity", 0)),
                    suggested_reroute_need_id=member.get("suggested_reroute_need_id"),
                    rerouted_from_need_id=member.get("rerouted_from_need_id"),
                    distance_km=_opt_float(member.get("distance_km")),
                    version=int(member.get("version", 1)),
                    created_at=str(member["created_at"]),
                    updated_at=str(member["updated_at"]),
                    location_latitude=_opt_float(shared_location.get("latitude")),
                    location_longitude=_opt_float(shared_location.get("longitude")),
                    location_updated_at=shared_location.get("updated_at"),
                )
            )
        return members

    def update_shared_location(
        self, run_id: str, user_id: str, latitude: float, longitude: float
    ) -> DispatchRunResponse:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")
        if str(run["volunteer_id"]) != user_id:
            raise ForbiddenError("Only the assigned volunteer can share location.")
        updated = self.repo.update_run_location(
            run_id, user_id, latitude, longitude
        )
        return self.run_response(updated)

    def delete_shared_location(self, run_id: str, user_id: str) -> None:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")
        if str(run["volunteer_id"]) != user_id:
            raise ForbiddenError("Only the assigned volunteer can stop sharing location.")
        self.repo.delete_run_location(run_id, user_id)

    def cancel_run(
        self,
        run_id: str,
        actor_id: str,
        payload: RunCancelRequest,
    ) -> DispatchRunResponse:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError("Dispatch run not found.")

        is_volunteer = str(run["volunteer_id"]) == actor_id
        manager_roles = {"ORGANIZATION_ADMIN", "COLLECTION_MANAGER", "SHELTER_MANAGER"}
        is_org_manager = False
        if not is_volunteer:
            for org_key in ("shelter_org_id", "donation_org_id"):
                membership = self.orgs.get_membership(
                    organization_id=str(run[org_key]), user_id=actor_id
                )
                if (
                    membership
                    and membership.get("membership_status") == "ACTIVE"
                    and str(membership.get("membership_role")) in manager_roles
                ):
                    is_org_manager = True
                    break
        if not (is_volunteer or is_org_manager):
            raise ForbiddenError(
                "Only the assigned volunteer or an organization manager may cancel this run."
            )

        need = self.repo.get_shelter_need(str(run["shelter_need_id"]))
        if need is None:
            raise NotFoundError("Destination shelter need not found.")

        updated = self.repo.cancel_run(
            run=run, need=need, actor_id=actor_id, reason=payload.reason
        )
        self._emit_notification(
            "RUN_CANCELLED",
            {
                "run_id": run_id,
                "donation_id": run["donation_id"],
                "shelter_need_id": need["need_id"],
                "released_quantity": int(run["claimed_quantity"]),
                "reason": payload.reason,
            },
        )
        return self.run_response(updated)

    def list_recent_events(self, limit: int = 30) -> list[DispatchEventResponse]:
        return [self.event_response(e) for e in self.repo.list_recent_events(limit=limit)]

    def compute_matches(
        self,
        *,
        city: str | None = None,
        vehicle_type: VehicleType = VehicleType.AUTO,
        limit: int = 12,
    ) -> list[DispatchMatchResponse]:
        donations = self.repo.list_available_donations(city=city, limit=50)
        needs = self.repo.list_shelter_needs(status="OPEN", city=city, limit=50)
        cap = VEHICLE_CAPACITY_MAP[vehicle_type]
        matches: list[DispatchMatchResponse] = []

        for don in donations:
            avail = int(don.get("available_quantity", 0))
            if avail <= 0:
                continue
            for need in needs:
                rem = int(need.get("remaining_unclaimed_need", 0))
                if rem <= 0:
                    continue
                dist = haversine_km(
                    _opt_float(don.get("lat")),
                    _opt_float(don.get("lng")),
                    _opt_float(need.get("lat")),
                    _opt_float(need.get("lng")),
                )
                severity = str(need.get("severity", "NORMAL"))
                min_temp = float(need.get("min_temp_c", 9.5))
                tags: list[str] = []
                score = 50.0

                if severity == "CRITICAL":
                    score += 45.0
                    tags.append(f"COLD WAVE {min_temp}C")
                elif severity == "HIGH":
                    score += 20.0
                    tags.append(f"CHILL ALERT {min_temp}C")

                if str(don.get("pickup_city", "")).lower() == str(need.get("city", "")).lower():
                    score += 15.0
                    tags.append("SAME CITY")

                allowed_cats = _CATEGORY_TO_DONATION.get(
                    str(need.get("item_category", "CLOTHING")), {"CLOTHING"}
                )
                if str(don.get("category", "")).upper() in allowed_cats:
                    score += 15.0
                    tags.append("CATEGORY MATCH")

                if dist is not None:
                    score += max(0.0, 25.0 - dist * 1.5)
                    tags.append(f"{dist} KM")

                matches.append(
                    DispatchMatchResponse(
                        donation_id=str(don["donation_id"]),
                        donation_title=str(don["title"]),
                        available_quantity=avail,
                        donation_version=int(don.get("version", 1)),
                        shelter_need_id=str(need["need_id"]),
                        shelter_name=str(need["shelter_name"]),
                        remaining_unclaimed_need=rem,
                        need_version=int(need.get("version", 1)),
                        city=str(need["city"]),
                        distance_km=dist,
                        recommended_quantity=min(cap, avail, rem),
                        cold_wave_severity=severity,
                        min_temp_c=min_temp,
                        match_score=round(score, 1),
                        reason_tags=tags,
                    )
                )

        matches.sort(key=lambda m: m.match_score, reverse=True)
        return matches[:limit]

    def _fetch_open_meteo_temp(self, lat: float, lng: float) -> float | None:
        base_url = self.settings.weather_api_base_url
        if not base_url.startswith("https://"):
            return None
        url = (
            f"{base_url}?latitude={lat}&longitude={lng}"
            "&current=temperature_2m&daily=temperature_2m_min"
            "&timezone=auto&forecast_days=1"
        )
        req = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "BlanketRun/1.0"},
        )  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=4.0) as resp:  # noqa: S310
                if resp.status != 200:
                    return None
                data = json.loads(resp.read().decode("utf-8"))
                daily = data.get("daily") or {}
                mins = daily.get("temperature_2m_min") or []
                if mins and mins[0] is not None:
                    return float(mins[0])
                current = data.get("current") or {}
                temp = current.get("temperature_2m")
                return float(temp) if temp is not None else None
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError):
            return None

    def sync_weather_priority(self, payload: WeatherSyncRequest) -> WeatherSyncResponse:
        needs = self.repo.list_shelter_needs(status="OPEN", city=payload.city, limit=50)
        updated_needs: list[ShelterNeedResponse] = []
        critical_ids: list[str] = []
        source = (
            "simulated"
            if payload.simulate_cold_wave or payload.simulated_temp_c is not None
            else "open-meteo"
        )

        fetched_temps: dict[tuple[float, float], float | None] = {}
        if source == "open-meteo":
            unique_coords = {
                (round(lat, 2), round(lng, 2))
                for need in needs
                if (lat := _opt_float(need.get("lat"))) is not None
                and (lng := _opt_float(need.get("lng"))) is not None
            }
            if unique_coords:
                with ThreadPoolExecutor(max_workers=min(6, len(unique_coords))) as pool:
                    futures = {
                        coord: pool.submit(self._fetch_open_meteo_temp, coord[0], coord[1])
                        for coord in unique_coords
                    }
                    for coord, fut in futures.items():
                        fetched_temps[coord] = fut.result()

        for need in needs:
            if payload.simulated_temp_c is not None:
                temp_c = payload.simulated_temp_c
            elif payload.simulate_cold_wave:
                temp_c = 4.2
            else:
                lat = _opt_float(need.get("lat"))
                lng = _opt_float(need.get("lng"))
                fetched = (
                    fetched_temps.get((round(lat, 2), round(lng, 2)))
                    if lat is not None and lng is not None
                    else None
                )
                temp_c = fetched if fetched is not None else float(need.get("min_temp_c", 9.5))

            severity = compute_cold_wave_severity(temp_c, self.settings)
            try:
                updated = self.repo.update_shelter_need_metrics(
                    need=need,
                    needed_quantity=int(need["needed_quantity"]),
                    remaining_unclaimed_need=int(need.get("remaining_unclaimed_need", 0)),
                    status=str(need["status"]),
                    min_temp_c=temp_c,
                    severity=severity,
                    expected_version=int(need["version"]),
                )
            except ConflictError:
                logger.warning(
                    "Skipped shelter need during weather sync due to concurrent update",
                    extra={"extra_fields": {"need_id": need.get("need_id")}},
                )
                continue
            updated_needs.append(self.need_response(updated))
            if severity == "CRITICAL":
                critical_ids.append(str(updated["need_id"]))

        if critical_ids:
            self._emit_notification(
                "COLD_WAVE_ALERT",
                {"critical_need_ids": critical_ids, "source": source},
            )
        return WeatherSyncResponse(
            updated_count=len(updated_needs),
            critical_need_ids=critical_ids,
            source=source,
            needs=updated_needs,
        )
