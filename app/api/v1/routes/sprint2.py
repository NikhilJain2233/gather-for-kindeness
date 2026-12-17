"""Donation, mission, and participation HTTP routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.logging import request_id_ctx
from app.core.rbac import AuthenticatedUser, PlatformRole, require_authenticated_user
from app.repositories.organizations import OrganizationsRepository
from app.schemas.common import APIResponse, PaginationMeta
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
from app.services.sprint2_service import Sprint2Service

router = APIRouter(tags=["Sprint 2"])
MANAGER_ROLES = {
    PlatformRole.ORGANIZATION_ADMIN,
    PlatformRole.COLLECTION_MANAGER,
    PlatformRole.SHELTER_MANAGER,
}


def get_service() -> Sprint2Service:
    return Sprint2Service()


def require_org_manager(org_id: str, user: AuthenticatedUser) -> None:
    membership = OrganizationsRepository().get_membership(
        organization_id=org_id, user_id=user.user_id
    )
    if membership is None or membership.get("membership_status") != "ACTIVE":
        raise ForbiddenError("Active organization membership is required.")
    try:
        role = PlatformRole(str(membership["membership_role"]))
    except ValueError as exc:
        raise ForbiddenError("Invalid organization role.") from exc
    if role not in MANAGER_ROLES:
        raise ForbiddenError("Organization manager role is required.")


@router.post(
    "/organizations/{organization_id}/donations",
    response_model=APIResponse[DonationResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_donation(
    organization_id: Annotated[str, Path(min_length=1)],
    payload: DonationCreateRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[DonationResponse]:
    require_org_manager(organization_id, user)
    data = service.create_donation(organization_id, user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get("/organizations/{organization_id}/donations")
async def list_donations(
    organization_id: Annotated[str, Path(min_length=1)],
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: str | None = None,
) -> APIResponse[list[DonationResponse]]:
    require_org_manager(organization_id, user)
    items, next_cursor = service.list_donations(organization_id, limit, cursor)
    return APIResponse(success=True, data=items, pagination=PaginationMeta(limit=limit, has_more=next_cursor is not None, next_cursor=next_cursor), request_id=request_id_ctx.get())


@router.get("/donations/{donation_id}", response_model=APIResponse[DonationPublicResponse])
async def get_donation(donation_id: str, service: Annotated[Sprint2Service, Depends(get_service)]) -> APIResponse[DonationPublicResponse]:
    return APIResponse(success=True, data=service.get_public_donation(donation_id), request_id=request_id_ctx.get())


@router.patch("/donations/{donation_id}", response_model=APIResponse[DonationResponse])
async def update_donation(
    donation_id: str,
    payload: DonationUpdateRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[DonationResponse]:
    current = service.donations.get_by_id(donation_id)
    if current is None:
        raise NotFoundError("Donation not found.")
    require_org_manager(str(current["organization_id"]), user)
    return APIResponse(success=True, data=service.update_donation(donation_id, payload), request_id=request_id_ctx.get())


@router.post("/donations/{donation_id}/cancel", response_model=APIResponse[DonationResponse])
async def cancel_donation(
    donation_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[DonationResponse]:
    current = service.donations.get_by_id(donation_id)
    if current is None:
        raise NotFoundError("Donation not found.")
    require_org_manager(str(current["organization_id"]), user)
    return APIResponse(success=True, data=service.cancel_donation(donation_id), request_id=request_id_ctx.get())


@router.post("/organizations/{organization_id}/missions", response_model=APIResponse[MissionResponse], status_code=status.HTTP_201_CREATED)
async def create_mission(
    organization_id: Annotated[str, Path(min_length=1)],
    payload: MissionCreateRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[MissionResponse]:
    require_org_manager(organization_id, user)
    return APIResponse(success=True, data=service.create_mission(organization_id, user.user_id, payload), request_id=request_id_ctx.get())


@router.get("/organizations/{organization_id}/missions")
async def list_org_missions(
    organization_id: Annotated[str, Path(min_length=1)],
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: str | None = None,
) -> APIResponse[list[MissionResponse]]:
    require_org_manager(organization_id, user)
    items, next_cursor = service.list_missions_org(organization_id, limit, cursor)
    return APIResponse(success=True, data=items, pagination=PaginationMeta(limit=limit, has_more=next_cursor is not None, next_cursor=next_cursor), request_id=request_id_ctx.get())


@router.get("/missions")
async def discover_missions(
    service: Annotated[Sprint2Service, Depends(get_service)],
    city: str | None = None,
    state: str | None = None,
    category: str | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: str | None = None,
):
    items, next_cursor = service.discover_missions(city, state, category, status_filter, limit, cursor)
    return APIResponse(success=True, data=items, pagination=PaginationMeta(limit=limit, has_more=next_cursor is not None, next_cursor=next_cursor), request_id=request_id_ctx.get())


@router.get("/missions/{mission_id}", response_model=APIResponse[MissionResponse])
async def get_mission(mission_id: str, service: Annotated[Sprint2Service, Depends(get_service)]) -> APIResponse[MissionResponse]:
    return APIResponse(success=True, data=service.get_public_mission(mission_id), request_id=request_id_ctx.get())


def require_mission_manager(mission_id: str, user: AuthenticatedUser, service: Sprint2Service) -> dict:
    mission = service.missions.get_by_id(mission_id)
    if mission is None:
        raise NotFoundError("Mission not found.")
    require_org_manager(str(mission["organization_id"]), user)
    return mission


@router.patch("/missions/{mission_id}", response_model=APIResponse[MissionResponse])
async def update_mission(
    mission_id: str,
    payload: MissionUpdateRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[MissionResponse]:
    require_mission_manager(mission_id, user, service)
    return APIResponse(success=True, data=service.update_mission(mission_id, payload), request_id=request_id_ctx.get())


@router.post("/missions/{mission_id}/publish", response_model=APIResponse[MissionResponse])
async def publish_mission(
    mission_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[MissionResponse]:
    require_mission_manager(mission_id, user, service)
    return APIResponse(success=True, data=service.publish_mission(mission_id), request_id=request_id_ctx.get())


@router.post("/missions/{mission_id}/cancel", response_model=APIResponse[MissionResponse])
async def cancel_mission(
    mission_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[MissionResponse]:
    require_mission_manager(mission_id, user, service)
    return APIResponse(success=True, data=service.cancel_mission(mission_id), request_id=request_id_ctx.get())


@router.post("/missions/{mission_id}/join", response_model=APIResponse[ParticipationResponse])
async def join_mission(
    mission_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[ParticipationResponse]:
    return APIResponse(success=True, data=service.join_mission(mission_id, user.user_id), request_id=request_id_ctx.get())


@router.delete("/missions/{mission_id}/join", status_code=status.HTTP_204_NO_CONTENT)
async def leave_mission(
    mission_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> None:
    service.leave_mission(mission_id, user.user_id)


@router.get("/users/me/missions")
async def list_my_missions(
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[Sprint2Service, Depends(get_service)],
) -> APIResponse[list[ParticipationResponse]]:
    return APIResponse(success=True, data=service.list_user_missions(user.user_id), request_id=request_id_ctx.get())
