"""Pydantic schemas for winter relief dispatch, shelter needs, rerouting, and proofs."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class WinterItemCategory(StrEnum):
    HEAVY_BLANKETS = "HEAVY_BLANKETS"
    THERMAL_JACKETS = "THERMAL_JACKETS"
    KIDS_WOOLENS = "KIDS_WOOLENS"
    SHAWLS_GLOVES = "SHAWLS_GLOVES"
    CLOTHING = "CLOTHING"


class VehicleType(StrEnum):
    SCOOTER = "SCOOTER"
    AUTO = "AUTO"
    HATCHBACK = "HATCHBACK"
    VAN = "VAN"


VEHICLE_CAPACITY_MAP: dict[VehicleType, int] = {
    VehicleType.SCOOTER: 5,
    VehicleType.AUTO: 12,
    VehicleType.HATCHBACK: 20,
    VehicleType.VAN: 40,
}


class ColdWaveSeverity(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    NORMAL = "NORMAL"


class ShelterNeedStatus(StrEnum):
    OPEN = "OPEN"
    FULFILLED = "FULFILLED"
    CANCELLED = "CANCELLED"


class DispatchRunStatus(StrEnum):
    CLAIMED = "CLAIMED"
    IN_TRANSIT = "IN_TRANSIT"
    REROUTE_NEEDED = "REROUTE_NEEDED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class ShelterNeedCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=120)
    item_category: WinterItemCategory = WinterItemCategory.HEAVY_BLANKETS
    needed_quantity: int = Field(gt=0, le=10000)
    min_temp_c: float = Field(default=9.5, ge=-30.0, le=50.0)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    contact_hint: str | None = Field(default=None, max_length=250)


class ShelterNeedUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    needed_quantity: int = Field(ge=0, le=10000)
    expected_version: int | None = Field(default=None, ge=1)
    min_temp_c: float | None = Field(default=None, ge=-30.0, le=50.0)
    reason: str | None = Field(default=None, max_length=300)


class ShelterNeedResponse(BaseModel):
    need_id: str
    organization_id: str
    shelter_name: str
    city: str
    state: str | None = None
    item_category: str
    needed_quantity: int
    in_transit_quantity: int
    fulfilled_quantity: int
    remaining_unclaimed_need: int
    min_temp_c: float
    severity: str
    lat: float | None = None
    lng: float | None = None
    contact_hint: str | None = None
    version: int
    status: str
    created_at: str
    updated_at: str


class DispatchClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    donation_id: str = Field(min_length=1, max_length=128)
    shelter_need_id: str = Field(min_length=1, max_length=128)
    quantity: int = Field(gt=0, le=40)
    vehicle_type: VehicleType = VehicleType.AUTO
    expected_donation_version: int | None = Field(default=None, ge=1)
    expected_need_version: int | None = Field(default=None, ge=1)


class DispatchRunResponse(BaseModel):
    run_id: str
    donation_id: str
    donation_org_id: str
    shelter_need_id: str
    shelter_org_id: str
    shelter_name: str
    volunteer_id: str
    vehicle_type: str
    claimed_quantity: int
    collected_quantity: int | None = None
    delivered_quantity: int | None = None
    surplus_quantity: int = 0
    suggested_reroute_need_id: str | None = None
    rerouted_from_need_id: str | None = None
    status: str
    proof_object_keys: list[str] = Field(default_factory=list)
    discrepancy_reason: str | None = None
    cancel_reason: str | None = None
    distance_km: float | None = None
    version: int = 1
    created_at: str
    updated_at: str
    delivered_at: str | None = None


class DispatchTrackingMemberResponse(BaseModel):
    run_id: str
    shelter_name: str
    status: str
    vehicle_type: str
    claimed_quantity: int
    surplus_quantity: int
    suggested_reroute_need_id: str | None = None
    rerouted_from_need_id: str | None = None
    distance_km: float | None = None
    version: int
    created_at: str
    updated_at: str
    location_latitude: float | None = None
    location_longitude: float | None = None
    location_updated_at: str | None = None


class DispatchRoutePointResponse(BaseModel):
    label: str
    city: str
    lat: float | None = None
    lng: float | None = None


class DispatchRouteResponse(BaseModel):
    run_id: str
    pickup: DispatchRoutePointResponse
    destination: DispatchRoutePointResponse
    suggested_destination: DispatchRoutePointResponse | None = None
    previous_destination: DispatchRoutePointResponse | None = None


class RunCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=2, max_length=300)


class DispatchClaimResponse(BaseModel):
    run: DispatchRunResponse
    pickup_otp: str
    delivery_pin: str


class ShelterNeedAdjustmentResponse(BaseModel):
    need: ShelterNeedResponse
    surplus_detected: int
    flagged_runs: list[DispatchRunResponse]


class RunPickupVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    otp: str = Field(min_length=4, max_length=12)
    actual_quantity: int | None = Field(default=None, gt=0, le=40)
    discrepancy_reason: str | None = Field(default=None, max_length=300)


class RunDeliveryVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pin: str = Field(min_length=4, max_length=12)
    actual_received_quantity: int = Field(gt=0, le=40)
    proof_object_keys: list[str] = Field(default_factory=list, max_length=5)
    inspection_notes: str | None = Field(default=None, max_length=500)
    discrepancy_reason: str | None = Field(default=None, max_length=300)


class RunRerouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_shelter_need_id: str | None = Field(default=None, min_length=1, max_length=128)
    split_quantity: int | None = Field(default=None, gt=0, le=40)


class RunRerouteResponse(BaseModel):
    primary_run: DispatchRunResponse
    split_run: DispatchRunResponse | None = None
    rerouted_quantity: int
    target_shelter_need: ShelterNeedResponse


class DispatchMatchResponse(BaseModel):
    donation_id: str
    donation_title: str
    available_quantity: int
    donation_version: int
    shelter_need_id: str
    shelter_name: str
    remaining_unclaimed_need: int
    need_version: int
    city: str
    distance_km: float | None = None
    recommended_quantity: int
    cold_wave_severity: str
    min_temp_c: float
    match_score: float
    reason_tags: list[str]


class WeatherSyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    simulate_cold_wave: bool = False
    simulated_temp_c: float | None = Field(default=None, ge=-30.0, le=50.0)
    city: str | None = Field(default=None, max_length=100)


class WeatherSyncResponse(BaseModel):
    updated_count: int
    critical_need_ids: list[str]
    source: str
    needs: list[ShelterNeedResponse]


class PresignProofRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1, max_length=128)
    content_type: str = Field(pattern="^image/(jpeg|png|webp)$")
    filename: str = Field(min_length=1, max_length=120)


class PresignProofResponse(BaseModel):
    upload_url: str
    object_key: str
    bucket: str
    expires_in_seconds: int
    required_headers: dict[str, str]


class DispatchEventResponse(BaseModel):
    event_id: str
    run_id: str
    event_type: str
    actor_id: str
    detail: str
    created_at: str
