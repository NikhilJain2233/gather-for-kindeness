from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ParcelItemType(StrEnum):
    BLANKET = "BLANKET"
    JACKET = "JACKET"


class CreateParcelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    committed_quantity: int = Field(gt=0)
    item_type: ParcelItemType
    size: str | None = Field(default=None, max_length=40)


class CreateParcelResponse(BaseModel):
    parcel_id: str
    donation_id: str
    qr_token: str
    item_type: str
    committed_quantity: int
    status: str


class ParcelResponse(BaseModel):
    parcel_id: str
    donation_id: str
    donor_id: str
    item_type: str
    committed_quantity: int
    status: str
    claim_id: str | None = None
    volunteer_id: str | None = None
    shelter_id: str | None = None
    collected_quantity: int | None = None
    received_quantity: int | None = None
    collected_at: str | None = None
    delivered_at: str | None = None


class AssignClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    volunteer_id: str
    collection_point_id: str
    shelter_id: str
    parcel_ids: list[str] = Field(min_length=1, max_length=25)


class ClaimResponse(BaseModel):
    claim_id: str
    volunteer_id: str
    donor_id: str
    donation_id: str
    collection_point_id: str
    shelter_id: str
    parcel_ids: list[str]
    status: str


class PickupVerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    qr_token: str = Field(min_length=32)
    actual_quantity: int = Field(ge=0)
    seal_code: str | None = Field(default=None, max_length=100)
    inspection_details: str | None = Field(default=None, max_length=1000)
    discrepancy_reason: str | None = Field(default=None, max_length=1000)


class DeliveryVerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    qr_token: str = Field(min_length=32)
    actual_received_quantity: int = Field(ge=0)
    inspection_notes: str | None = Field(default=None, max_length=1000)
    discrepancy_reason: str | None = Field(default=None, max_length=1000)


class CreateOfferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    donation_id: str
    parcel_ids: list[str] = Field(min_length=1, max_length=25)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius_meters: int = Field(default=5000, ge=100, le=50000)


class OfferLockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offer_id: str
