"""Business rules for donation inventory, missions, and participation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.repositories.sprint2 import DonationsRepository, MissionsRepository
from app.schemas.sprint2 import (
    DonationCreateRequest,
    DonationPublicResponse,
    DonationResponse,
    DonationUpdateRequest,
    MissionCreateRequest,
    MissionResponse,
    MissionUpdateRequest,
    ParticipationResponse,
)


def iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    return str(value)


class Sprint2Service:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.donations = DonationsRepository(self.settings)
        self.missions = MissionsRepository(self.settings)

    @staticmethod
    def donation_response(item: dict[str, Any]) -> DonationResponse:
        data = {k: item.get(k) for k in DonationResponse.model_fields}
        data["created_at"] = str(item["created_at"])
        data["updated_at"] = str(item["updated_at"])
        data["expiry_at"] = iso(item.get("expiry_at"))
        data["version"] = int(item.get("version", 1))
        if item.get("lat") is not None:
            data["lat"] = float(item["lat"])
        if item.get("lng") is not None:
            data["lng"] = float(item["lng"])
        if item.get("warmth_rating") is not None:
            data["warmth_rating"] = int(item["warmth_rating"])
        return DonationResponse(**data)

    @staticmethod
    def donation_public_response(item: dict[str, Any]) -> DonationPublicResponse:
        return DonationPublicResponse(
            donation_id=str(item["donation_id"]),
            organization_id=str(item["organization_id"]),
            title=str(item["title"]),
            description=item.get("description"),
            category=str(item["category"]),
            quantity=int(item["quantity"]),
            item_type=item.get("item_type"),
            committed_quantity=item.get("committed_quantity"),
            unit=str(item["unit"]),
            available_quantity=int(item["available_quantity"]),
            status=str(item["status"]),
            version=int(item.get("version", 1)),
            pickup_city=str(item["pickup_city"]),
            pickup_state=str(item["pickup_state"]),
            lat=float(item["lat"]) if item.get("lat") is not None else None,
            lng=float(item["lng"]) if item.get("lng") is not None else None,
            warmth_rating=int(item["warmth_rating"]) if item.get("warmth_rating") is not None else None,
            expiry_at=iso(item.get("expiry_at")),
            created_at=str(item["created_at"]),
        )

    @staticmethod
    def mission_response(item: dict[str, Any]) -> MissionResponse:
        return MissionResponse(
            mission_id=str(item["mission_id"]),
            organization_id=str(item["organization_id"]),
            created_by=str(item["created_by"]),
            donation_id=item.get("donation_id"),
            title=str(item["title"]),
            description=item.get("description"),
            category=str(item["category"]),
            location_city=str(item["location_city"]),
            location_state=str(item["location_state"]),
            location_description=item.get("location_description"),
            starts_at=str(item["starts_at"]),
            ends_at=str(item["ends_at"]),
            capacity=int(item["capacity"]),
            participant_count=int(item.get("participant_count", 0)),
            status=str(item["status"]),
            requirements=list(item.get("requirements") or []),
            estimated_xp=int(item.get("estimated_xp", 0)),
            created_at=str(item["created_at"]),
            updated_at=str(item["updated_at"]),
        )

    def create_donation(self, organization_id: str, user_id: str, payload: DonationCreateRequest) -> DonationResponse:
        data = payload.model_dump(exclude_unset=True)
        data["category"] = payload.category.value
        if payload.item_type:
            data["item_type"] = payload.item_type.upper()
        if payload.expiry_at:
            data["expiry_at"] = iso(payload.expiry_at)
        return self.donation_response(self.donations.create(organization_id=organization_id, created_by=user_id, payload=data))

    def list_donations(self, organization_id: str, limit: int, cursor: str | None):
        items, next_cursor = self.donations.list_for_org(organization_id, limit, cursor)
        return [self.donation_response(i) for i in items], next_cursor

    def get_public_donation(self, donation_id: str) -> DonationPublicResponse:
        item = self.donations.get_by_id(donation_id)
        if item is None:
            raise NotFoundError("Donation not found.")
        return self.donation_public_response(item)

    def update_donation(self, donation_id: str, payload: DonationUpdateRequest) -> DonationResponse:
        updates = payload.model_dump(exclude_unset=True)
        if payload.category:
            updates["category"] = payload.category.value
        if payload.expiry_at:
            updates["expiry_at"] = iso(payload.expiry_at)
        return self.donation_response(self.donations.update(donation_id, updates))

    def cancel_donation(self, donation_id: str) -> DonationResponse:
        return self.donation_response(self.donations.cancel(donation_id))

    def create_mission(self, organization_id: str, user_id: str, payload: MissionCreateRequest) -> MissionResponse:
        data = payload.model_dump(exclude_unset=True)
        data["category"] = payload.category.value
        data["starts_at"] = iso(payload.starts_at)
        data["ends_at"] = iso(payload.ends_at)
        if payload.donation_id:
            donation = self.donations.get_by_id(payload.donation_id)
            if donation is None or donation["organization_id"] != organization_id:
                raise BadRequestError("Donation not found in this organization.")
        return self.mission_response(self.missions.create(organization_id=organization_id, created_by=user_id, payload=data))

    def list_missions_org(self, organization_id: str, limit: int, cursor: str | None):
        items, next_cursor = self.missions.list_for_org(organization_id, limit, cursor)
        return [self.mission_response(i) for i in items], next_cursor

    def discover_missions(self, city, state, category, status, limit, cursor):
        items, next_cursor = self.missions.discover(city=city, state=state, category=category, status=status, limit=limit, cursor=cursor)
        return [self.mission_response(i) for i in items if i.get("status") != "DRAFT"], next_cursor

    def get_public_mission(self, mission_id: str) -> MissionResponse:
        item = self.missions.get_by_id(mission_id)
        if item is None or item.get("status") == "DRAFT":
            raise NotFoundError("Mission not found.")
        return self.mission_response(item)

    def update_mission(self, mission_id: str, payload: MissionUpdateRequest) -> MissionResponse:
        current = self.missions.get_by_id(mission_id)
        if current is None:
            raise NotFoundError("Mission not found.")
        updates = payload.model_dump(exclude_unset=True)
        if payload.category:
            updates["category"] = payload.category.value
        if payload.starts_at:
            updates["starts_at"] = iso(payload.starts_at)
        if payload.ends_at:
            updates["ends_at"] = iso(payload.ends_at)
        starts = updates.get("starts_at", current["starts_at"])
        ends = updates.get("ends_at", current["ends_at"])
        if datetime.fromisoformat(str(ends).replace("Z", "+00:00")) <= datetime.fromisoformat(str(starts).replace("Z", "+00:00")):
            raise BadRequestError("ends_at must be after starts_at")
        return self.mission_response(self.missions.update(mission_id, updates))

    def publish_mission(self, mission_id: str) -> MissionResponse:
        return self.mission_response(self.missions.set_status(mission_id, "OPEN"))

    def cancel_mission(self, mission_id: str) -> MissionResponse:
        return self.mission_response(self.missions.set_status(mission_id, "CANCELLED"))

    def join_mission(self, mission_id: str, user_id: str) -> ParticipationResponse:
        item = self.missions.join(mission_id, user_id)
        return ParticipationResponse(
            participation_id=str(item["participation_id"]),
            mission_id=str(item["mission_id"]),
            user_id=str(item["user_id"]),
            organization_id=str(item["organization_id"]),
            status=str(item["status"]),
            joined_at=str(item["joined_at"]),
            updated_at=str(item["updated_at"]),
        )

    def leave_mission(self, mission_id: str, user_id: str) -> None:
        self.missions.leave(mission_id, user_id)

    def list_user_missions(self, user_id: str) -> list[ParticipationResponse]:
        return [ParticipationResponse(
            participation_id=str(i["participation_id"]),
            mission_id=str(i["mission_id"]),
            user_id=str(i["user_id"]),
            organization_id=str(i["organization_id"]),
            status=str(i["status"]),
            joined_at=str(i["joined_at"]),
            updated_at=str(i["updated_at"]),
        ) for i in self.missions.list_user_missions(user_id)]
