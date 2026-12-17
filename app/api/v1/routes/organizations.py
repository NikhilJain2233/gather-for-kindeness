"""Organization management and membership endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.core.logging import request_id_ctx
from app.core.rbac import (
    AuthenticatedUser,
    OrganizationContext,
    PlatformRole,
    get_optional_user,
    require_organization_membership,
    require_organization_role,
    require_platform_role,
    require_verified_user,
)
from app.schemas.common import APIResponse
from app.schemas.organization import (
    OrganizationCreateRequest,
    OrganizationMemberCreateRequest,
    OrganizationMemberUpdateRequest,
    OrganizationMemberResponse,
    OrganizationResponse,
    OrganizationUpdateRequest,
)
from app.services.organization_service import OrganizationService

router = APIRouter(prefix="/organizations", tags=["Organizations"])


def get_organization_service() -> OrganizationService:
    return OrganizationService()


@router.post(
    "",
    response_model=APIResponse[OrganizationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new organization (creator becomes ORGANIZATION_ADMIN)",
)
async def create_organization(
    payload: OrganizationCreateRequest,
    verified_user: Annotated[AuthenticatedUser, Depends(require_verified_user)],
    _role_check: Annotated[
        AuthenticatedUser,
        Depends(
            require_platform_role(
                PlatformRole.VOLUNTEER,
                PlatformRole.ORGANIZATION_ADMIN,
                PlatformRole.PLATFORM_ADMIN,
            )
        ),
    ],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> APIResponse[OrganizationResponse]:
    organization = service.create_organization(verified_user, payload)
    return APIResponse(
        success=True,
        data=organization,
        message="Organization created with PENDING verification status.",
        request_id=request_id_ctx.get(),
    )


@router.get(
    "",
    response_model=APIResponse[list[OrganizationResponse]],
    summary="Find organizations by name prefix, verification status, or city",
)
async def find_organizations(
    viewer: Annotated[AuthenticatedUser | None, Depends(get_optional_user)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
    name_prefix: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    verification_status: Annotated[
        str | None, Query(pattern="^(PENDING|VERIFIED|REJECTED|SUSPENDED)$")
    ] = None,
    city: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> APIResponse[list[OrganizationResponse]]:
    _ = viewer
    results = service.find_organizations(
        name_prefix=name_prefix,
        verification_status=verification_status,
        city=city,
        limit=limit,
    )
    return APIResponse(success=True, data=results, request_id=request_id_ctx.get())


@router.get(
    "/{organization_id}",
    response_model=APIResponse[OrganizationResponse],
    summary="Get organization details by ID",
)
async def get_organization(
    organization_id: Annotated[str, Path(..., min_length=1, max_length=128)],
    viewer: Annotated[AuthenticatedUser | None, Depends(get_optional_user)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> APIResponse[OrganizationResponse]:
    _ = viewer
    organization = service.get_organization(organization_id)
    return APIResponse(success=True, data=organization, request_id=request_id_ctx.get())


@router.patch(
    "/{organization_id}",
    response_model=APIResponse[OrganizationResponse],
    summary="Update organization details (ORGANIZATION_ADMIN only)",
)
async def update_organization(
    payload: OrganizationUpdateRequest,
    org_ctx: Annotated[
        OrganizationContext,
        Depends(require_organization_role(PlatformRole.ORGANIZATION_ADMIN)),
    ],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> APIResponse[OrganizationResponse]:
    organization = service.update_organization(org_ctx.organization_id, payload)
    return APIResponse(
        success=True,
        data=organization,
        message="Organization updated successfully.",
        request_id=request_id_ctx.get(),
    )


@router.post(
    "/{organization_id}/members",
    response_model=APIResponse[OrganizationMemberResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Add a member to an organization (ORGANIZATION_ADMIN only)",
)
async def add_organization_member(
    payload: OrganizationMemberCreateRequest,
    org_ctx: Annotated[
        OrganizationContext,
        Depends(require_organization_role(PlatformRole.ORGANIZATION_ADMIN)),
    ],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> APIResponse[OrganizationMemberResponse]:
    membership = service.add_member(org_ctx.organization_id, payload)
    return APIResponse(
        success=True,
        data=membership,
        message="Organization member added successfully.",
        request_id=request_id_ctx.get(),
    )


@router.get(
    "/{organization_id}/members",
    response_model=APIResponse[list[OrganizationMemberResponse]],
    summary="List organization members (active organization members only)",
)
async def list_organization_members(
    org_ctx: Annotated[OrganizationContext, Depends(require_organization_membership)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> APIResponse[list[OrganizationMemberResponse]]:
    members = service.list_members(org_ctx.organization_id)
    return APIResponse(success=True, data=members, request_id=request_id_ctx.get())


@router.patch(
    "/{organization_id}/members/{user_id}",
    response_model=APIResponse[OrganizationMemberResponse],
)
async def update_organization_member(
    payload: OrganizationMemberUpdateRequest,
    org_ctx: Annotated[
        OrganizationContext,
        Depends(require_organization_role(PlatformRole.ORGANIZATION_ADMIN)),
    ],
    user_id: Annotated[str, Path(..., min_length=1, max_length=128)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> APIResponse[OrganizationMemberResponse]:
    membership = service.update_member_role(
        org_ctx.organization_id, user_id, payload.membership_role.value
    )
    return APIResponse(success=True, data=membership, request_id=request_id_ctx.get())


@router.delete(
    "/{organization_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_organization_member(
    org_ctx: Annotated[
        OrganizationContext,
        Depends(require_organization_role(PlatformRole.ORGANIZATION_ADMIN)),
    ],
    user_id: Annotated[str, Path(..., min_length=1, max_length=128)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> None:
    service.remove_member(org_ctx.organization_id, user_id)

