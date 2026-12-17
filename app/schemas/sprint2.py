"""Pydantic models for donation inventory and mission management."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DonationCategory(StrEnum):
    FOOD = "FOOD"
    CLOTHING = "CLOTHING"
    BOOKS = "BOOKS"
    MEDICINE = "MEDICINE"
    HYGIENE = "HYGIENE"
    HOUSEHOLD = "HOUSEHOLD"
    OTHER = "OTHER"


class DonationStatus(StrEnum):
    DRAFT = "DRAFT"
    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    EXHAUSTED = "EXHAUSTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class MissionCategory(StrEnum):
    FOOD_DISTRIBUTION = "FOOD_DISTRIBUTION"
    FOOD_COLLECTION = "FOOD_COLLECTION"
    CLOTHING_DISTRIBUTION = "CLOTHING_DISTRIBUTION"
    CLEANUP = "CLEANUP"
    COMMUNITY_SUPPORT = "COMMUNITY_SUPPORT"
    SHELTER_SUPPORT = "SHELTER_SUPPORT"
    OTHER = "OTHER"


class MissionStatus(StrEnum):
    DRAFT = "DRAFT"
    OPEN = "OPEN"
    FULL = "FULL"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class DonationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    category: DonationCategory
    quantity: int = Field(gt=0)
    item_type: str | None = Field(default=None, max_length=40)
    committed_quantity: int | None = Field(default=None, gt=0)
    unit: str = Field(min_length=1, max_length=40)
    pickup_city: str = Field(min_length=2, max_length=100)
    pickup_state: str = Field(min_length=2, max_length=100)
    pickup_instructions: str | None = Field(default=None, max_length=1000)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    warmth_rating: int | None = Field(default=None, ge=1, le=10)
    expiry_at: datetime | None = None

    @field_validator("title", "unit", "pickup_city", "pickup_state", "pickup_instructions")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class DonationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    category: DonationCategory | None = None
    quantity: int | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, min_length=1, max_length=40)
    pickup_city: str | None = Field(default=None, min_length=2, max_length=100)
    pickup_state: str | None = Field(default=None, min_length=2, max_length=100)
    pickup_instructions: str | None = Field(default=None, max_length=1000)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    warmth_rating: int | None = Field(default=None, ge=1, le=10)
    expiry_at: datetime | None = None


class DonationResponse(BaseModel):
    donation_id: str
    organization_id: str
    created_by: str
    title: str
    description: str | None = None
    category: str
    quantity: int
    item_type: str | None = None
    committed_quantity: int | None = None
    collected_quantity: int = 0
    remaining_quantity: int | None = None
    unit: str
    available_quantity: int
    reserved_quantity: int
    status: str
    version: int = 1
    pickup_city: str
    pickup_state: str
    pickup_instructions: str | None = None
    lat: float | None = None
    lng: float | None = None
    warmth_rating: int | None = None
    expiry_at: str | None = None
    created_at: str
    updated_at: str


class DonationPublicResponse(BaseModel):
    donation_id: str
    organization_id: str
    title: str
    description: str | None = None
    category: str
    quantity: int
    item_type: str | None = None
    committed_quantity: int | None = None
    unit: str
    available_quantity: int
    status: str
    version: int = 1
    pickup_city: str
    pickup_state: str
    lat: float | None = None
    lng: float | None = None
    warmth_rating: int | None = None
    expiry_at: str | None = None
    created_at: str


class MissionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    donation_id: str | None = None
    title: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    category: MissionCategory
    location_city: str = Field(min_length=2, max_length=100)
    location_state: str = Field(min_length=2, max_length=100)
    location_description: str | None = Field(default=None, max_length=1000)
    starts_at: datetime
    ends_at: datetime
    capacity: int = Field(gt=0)
    requirements: list[str] = Field(default_factory=list)
    estimated_xp: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _validate_dates(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class MissionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    category: MissionCategory | None = None
    location_city: str | None = Field(default=None, min_length=2, max_length=100)
    location_state: str | None = Field(default=None, min_length=2, max_length=100)
    location_description: str | None = Field(default=None, max_length=1000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    capacity: int | None = Field(default=None, gt=0)
    requirements: list[str] | None = None
    estimated_xp: int | None = Field(default=None, ge=0)


class MissionResponse(BaseModel):
    mission_id: str
    organization_id: str
    created_by: str
    donation_id: str | None = None
    title: str
    description: str | None = None
    category: str
    location_city: str
    location_state: str
    location_description: str | None = None
    starts_at: str
    ends_at: str
    capacity: int
    participant_count: int
    status: str
    requirements: list[str]
    estimated_xp: int
    created_at: str
    updated_at: str


class ParticipationResponse(BaseModel):
    participation_id: str
    mission_id: str
    user_id: str
    organization_id: str
    status: str
    joined_at: str
    updated_at: str
