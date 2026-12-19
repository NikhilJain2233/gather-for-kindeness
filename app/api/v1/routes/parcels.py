from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.core.rbac import AuthenticatedUser, require_authenticated_user
from app.api.v1.routes.sprint2 import require_org_manager
from app.repositories.organizations import OrganizationsRepository
from app.repositories.parcels import ParcelsRepository
from app.repositories.sprint2 import DonationsRepository
from app.schemas.common import APIResponse
from app.schemas.parcels import (
    AssignClaimRequest,
    CreateParcelRequest,
    CreateParcelResponse,
    CreateOfferRequest,
    DeliveryVerificationRequest,
    ParcelResponse,
    PickupVerificationRequest,
)

router = APIRouter(prefix="/parcels", tags=["Parcels"])


def parcels_repo() -> ParcelsRepository:
    return ParcelsRepository()


def parcel_response(item: dict) -> ParcelResponse:
    return ParcelResponse(
        parcel_id=item["parcel_id"],
        donation_id=item["donation_id"],
        donor_id=item["donor_id"],
        item_type=item["item_type"],
        committed_quantity=item["committed_quantity"],
        status=item["status"],
        claim_id=item.get("claim_id"),
        volunteer_id=item.get("volunteer_id"),
        shelter_id=item.get("shelter_id"),
        collected_quantity=item.get("collected_quantity"),
        received_quantity=item.get("received_quantity"),
        collected_at=item.get("collected_at"),
        delivered_at=item.get("delivered_at"),
    )


@router.post("/offers")
async def create_offer(
    payload: CreateOfferRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)],
) -> APIResponse[dict]:
    donation = DonationsRepository().get_by_id(payload.donation_id)
    if donation is None:
        raise NotFoundError("Donation not found.")
    if donation.get("donor_id", donation.get("created_by")) != user.user_id:
        raise ForbiddenError("Only the donor can create a pickup offer.")
    offer = repo.create_offer(
        donation_id=payload.donation_id,
        donor_id=user.user_id,
        parcel_ids=payload.parcel_ids,
        latitude=payload.latitude,
        longitude=payload.longitude,
        radius_meters=payload.radius_meters,
    )
    return APIResponse(success=True, data=offer)


@router.get("/offers/nearby")
async def nearby_offers(
    latitude: float,
    longitude: float,
    radius_meters: int = 5000,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)] = None,
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)] = None,
) -> APIResponse[list[dict]]:
    _ = user
    return APIResponse(
        success=True,
        data=repo.nearby_offers(latitude, longitude, radius_meters),
    )


@router.post("/offers/{offer_id}/open")
async def open_offer(
    offer_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)],
) -> APIResponse[dict]:
    return APIResponse(success=True, data=repo.lock_offer(offer_id, user.user_id))


@router.post("/offers/{offer_id}/confirm")
async def confirm_offer(
    offer_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)],
) -> APIResponse[dict]:
    return APIResponse(success=True, data=repo.confirm_offer(offer_id, user.user_id))


@router.post("/donations/{donation_id}", response_model=APIResponse[CreateParcelResponse])
async def create_parcel(
    donation_id: str,
    payload: CreateParcelRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)],
) -> APIResponse[CreateParcelResponse]:
    donation = DonationsRepository().get_by_id(donation_id)
    if donation is None:
        raise NotFoundError("Donation not found.")
    if donation.get("donor_id", donation.get("created_by")) != user.user_id:
        raise ForbiddenError("Only the donor can create parcels for this donation.")
    parcel, token = repo.create_parcel(
        donation, payload.item_type.value, payload.committed_quantity, payload.size
    )
    return APIResponse(
        success=True,
        data=CreateParcelResponse(
            parcel_id=parcel["parcel_id"],
            donation_id=donation_id,
            qr_token=token,
            item_type=parcel["item_type"],
            committed_quantity=parcel["committed_quantity"],
            status=parcel["status"],
        ),
    )


@router.get("/donations/{donation_id}")
async def list_parcels(
    donation_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)],
) -> APIResponse[list[ParcelResponse]]:
    donation = DonationsRepository().get_by_id(donation_id)
    if donation is None:
        raise NotFoundError("Donation not found.")
    if donation.get("donor_id", donation.get("created_by")) != user.user_id:
        raise ForbiddenError("Only the donor can view these parcels.")
    return APIResponse(
        success=True,
        data=[
            parcel_response(item)
            for item in repo.list_donation_parcels(donation_id)
            if item.get("SK", "").startswith("PARCEL#")
        ],
    )


@router.post("/claims")
async def assign_claim(
    payload: AssignClaimRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)],
) -> APIResponse[dict]:
    require_org_manager(payload.collection_point_id, user)
    orgs = OrganizationsRepository()
    collection_org = orgs.get_organization_by_id(payload.collection_point_id)
    if collection_org is None:
        raise NotFoundError("Collection point not found.")
    collection_membership = orgs.get_membership(
        organization_id=payload.collection_point_id,
        user_id=payload.volunteer_id,
    )
    if not collection_membership or collection_membership.get("membership_status") != "ACTIVE":
        raise ForbiddenError("Volunteer is not an active collection-point member.")
    parcels = [repo.get_parcel(parcel_id) for parcel_id in payload.parcel_ids]
    if any(parcel is None for parcel in parcels):
        raise NotFoundError("Parcel not found.")
    parcel_items = [parcel for parcel in parcels if parcel is not None]
    donation_ids = {parcel["donation_id"] for parcel in parcel_items}
    if len(donation_ids) != 1:
        raise ConflictError("All parcels must belong to the same donation.")
    donation_id = next(iter(donation_ids))
    donation = DonationsRepository().get_by_id(donation_id)
    if donation is None:
        raise NotFoundError("Donation not found.")
    shelter = orgs.get_organization_by_id(payload.shelter_id)
    if shelter is None:
        raise NotFoundError("Destination shelter not found.")
    if shelter.get("organization_type") != "SHELTER":
        raise ConflictError("Destination organization is not a shelter.")
    claim = repo.create_claim(
        donation=donation,
        volunteer_id=payload.volunteer_id,
        collection_point_id=payload.collection_point_id,
        shelter_id=payload.shelter_id,
        parcel_ids=payload.parcel_ids,
    )
    return APIResponse(success=True, data=claim)


@router.post("/verify-pickup")
async def verify_pickup(
    payload: PickupVerificationRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)],
) -> APIResponse[dict]:
    parcel = repo.resolve_qr(payload.qr_token)
    if parcel is None:
        raise NotFoundError("Invalid QR verification token.")
    claim_id = parcel.get("claim_id")
    if not claim_id:
        raise ConflictError("Parcel is not assigned.")
    claim = repo.get_claim(parcel["donation_id"], claim_id)
    if not claim:
        raise NotFoundError("Pickup claim not found.")
    if claim["volunteer_id"] != user.user_id:
        raise ForbiddenError("This parcel is not assigned to the authenticated volunteer.")
    verified = repo.verify_pickup(
        parcel=parcel,
        claim=claim,
        volunteer_id=user.user_id,
        actual_quantity=payload.actual_quantity,
        seal_code=payload.seal_code,
        inspection_details=payload.inspection_details,
        discrepancy_reason=payload.discrepancy_reason,
    )
    return APIResponse(success=True, data=verified)


@router.post("/{parcel_id}/verify-delivery")
async def verify_delivery(
    parcel_id: str,
    payload: DeliveryVerificationRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[ParcelsRepository, Depends(parcels_repo)],
) -> APIResponse[dict]:
    parcel = repo.resolve_qr(payload.qr_token)
    if parcel is None or parcel["parcel_id"] != parcel_id:
        raise NotFoundError("Invalid parcel or QR verification token.")
    membership = OrganizationsRepository().get_membership(
        organization_id=parcel["shelter_id"], user_id=user.user_id
    )
    if not membership or membership.get("membership_status") != "ACTIVE":
        raise ForbiddenError("Receiver is not a member of the destination shelter.")
    if parcel.get("status") not in {"COLLECTED", "COLLECTED_WITH_DISCREPANCY", "IN_TRANSIT"}:
        raise ConflictError("Parcel must be collected before delivery.")
    if parcel.get("volunteer_id") == user.user_id:
        raise ForbiddenError("Volunteer cannot confirm their own delivery.")
    verified = repo.verify_delivery(
        parcel=parcel,
        receiver_id=user.user_id,
        actual_quantity=payload.actual_received_quantity,
        inspection_notes=payload.inspection_notes,
        discrepancy_reason=payload.discrepancy_reason,
    )
    return APIResponse(success=True, data=verified)
