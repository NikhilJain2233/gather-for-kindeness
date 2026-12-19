"""User profile management endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.core.logging import request_id_ctx
from app.core.rbac import (
    AuthenticatedUser,
    get_optional_user,
    require_authenticated_user,
)
from app.schemas.common import APIResponse
from app.schemas.location import LocationUpdateRequest
from app.schemas.organization import OrganizationMemberResponse
from app.schemas.user import (
    PrivateUserProfileResponse,
    PublicUserProfileResponse,
    UserProfileCreateRequest,
    UserProfileUpdateRequest,
)
from app.services.organization_service import OrganizationService
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users"])


def get_user_service() -> UserService:
    return UserService()


def get_organization_service() -> OrganizationService:
    return OrganizationService()


@router.put("/me/location")
async def update_my_location(
    payload: LocationUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
) -> APIResponse[dict]:
    from app.repositories.users import UsersRepository

    repo = UsersRepository()
    profile = repo.get_profile_by_user_id(current_user.user_id)
    if profile is None:
        from app.core.exceptions import NotFoundError

        raise NotFoundError("User profile not found.")
    repo.update_profile(
        user_id=current_user.user_id,
        current_profile=profile,
        updates={"location": {"latitude": payload.latitude, "longitude": payload.longitude}},
    )
    return APIResponse(success=True, data={"latitude": payload.latitude, "longitude": payload.longitude})


@router.post(
    "/profile",
    response_model=APIResponse[PrivateUserProfileResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create profile for the authenticated user",
)
async def create_profile(
    payload: UserProfileCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[UserService, Depends(get_user_service)],
) -> APIResponse[PrivateUserProfileResponse]:
    profile = service.create_profile(current_user, payload)
    return APIResponse(
        success=True,
        data=profile,
        message="User profile created successfully.",
        request_id=request_id_ctx.get(),
    )


@router.get(
    "/me",
    response_model=APIResponse[PrivateUserProfileResponse],
    summary="Get the authenticated user's private profile",
)
async def get_my_profile(
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[UserService, Depends(get_user_service)],
) -> APIResponse[PrivateUserProfileResponse]:
    profile = service.get_my_profile(current_user)
    return APIResponse(success=True, data=profile, request_id=request_id_ctx.get())


@router.patch(
    "/me",
    response_model=APIResponse[PrivateUserProfileResponse],
    summary="Update the authenticated user's profile",
)
async def update_my_profile(
    payload: UserProfileUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[UserService, Depends(get_user_service)],
) -> APIResponse[PrivateUserProfileResponse]:
    profile = service.update_my_profile(current_user, payload)
    return APIResponse(
        success=True,
        data=profile,
        message="User profile updated successfully.",
        request_id=request_id_ctx.get(),
    )


@router.get(
    "/me/organizations",
    response_model=APIResponse[list[OrganizationMemberResponse]],
    summary="List organizations the authenticated user belongs to",
)
async def list_my_organizations(
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    org_service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> APIResponse[list[OrganizationMemberResponse]]:
    memberships = org_service.list_user_organizations(current_user.user_id)
    return APIResponse(success=True, data=memberships, request_id=request_id_ctx.get())


@router.get(
    "/{user_id}",
    response_model=APIResponse[PublicUserProfileResponse],
    summary="Get public profile for a user",
)
async def get_public_profile(
    user_id: Annotated[str, Path(..., min_length=1, max_length=128)],
    viewer: Annotated[AuthenticatedUser | None, Depends(get_optional_user)],
    service: Annotated[UserService, Depends(get_user_service)],
) -> APIResponse[PublicUserProfileResponse]:
    _ = viewer  # Public view never exposes private fields regardless of caller
    profile = service.get_public_profile(user_id)
    return APIResponse(success=True, data=profile, request_id=request_id_ctx.get())

