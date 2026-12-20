"""Winter blanket relief dispatch routes: shelter needs, atomic claims, reroutes, S3."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.api.v1.routes.sprint2 import require_org_manager
from app.core.logging import request_id_ctx
from app.core.rbac import (
    AuthenticatedUser,
    PlatformRole,
    require_authenticated_user,
    require_platform_role,
)
from app.schemas.common import APIResponse
from app.schemas.dispatch import (
    DispatchClaimRequest,
    DispatchClaimResponse,
    DispatchEventResponse,
    DispatchMatchResponse,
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
from app.schemas.location import LocationUpdateRequest
from app.services.dispatch_service import DispatchService

router = APIRouter(prefix="/dispatch", tags=["Dispatch"])


def get_dispatch_service() -> DispatchService:
    return DispatchService()


@router.post(
    "/organizations/{organization_id}/needs",
    response_model=APIResponse[ShelterNeedResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register a shelter winter item demand",
)
async def create_shelter_need(
    organization_id: Annotated[str, Path(min_length=1)],
    payload: ShelterNeedCreateRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[ShelterNeedResponse]:
    require_org_manager(organization_id, user)
    data = service.create_shelter_need(organization_id, user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/runs/{run_id}/tracking",
    response_model=APIResponse[list[DispatchTrackingMemberResponse]],
    summary="List opt-in live locations for volunteers in the same active campaign",
)
async def get_dispatch_tracking_group(
    run_id: Annotated[str, Path(min_length=1)],
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[list[DispatchTrackingMemberResponse]]:
    data = service.get_tracking_group(run_id, user.user_id)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.put(
    "/runs/{run_id}/location",
    response_model=APIResponse[DispatchRunResponse],
    summary="Opt in and update the assigned volunteer's live run location",
)
async def share_dispatch_run_location(
    run_id: Annotated[str, Path(min_length=1)],
    payload: LocationUpdateRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[DispatchRunResponse]:
    data = service.update_shared_location(
        run_id, user.user_id, payload.latitude, payload.longitude
    )
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.delete(
    "/runs/{run_id}/location",
    response_model=APIResponse[dict[str, bool]],
    summary="Opt out and remove the assigned volunteer's shared live location",
)
async def stop_sharing_dispatch_run_location(
    run_id: Annotated[str, Path(min_length=1)],
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[dict[str, bool]]:
    service.delete_shared_location(run_id, user.user_id)
    return APIResponse(
        success=True,
        data={"location_removed": True},
        request_id=request_id_ctx.get(),
    )


@router.patch(
    "/organizations/{organization_id}/needs/{need_id}",
    response_model=APIResponse[ShelterNeedAdjustmentResponse],
    summary="Update shelter need (auto-detects mid-route surplus and flags active runs)",
)
async def adjust_shelter_need(
    organization_id: Annotated[str, Path(min_length=1)],
    need_id: Annotated[str, Path(min_length=1)],
    payload: ShelterNeedUpdateRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[ShelterNeedAdjustmentResponse]:
    require_org_manager(organization_id, user)
    data = service.adjust_shelter_need(organization_id, need_id, user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/organizations/{organization_id}/needs",
    response_model=APIResponse[list[ShelterNeedResponse]],
    summary="List all winter needs registered for a shelter organization",
)
async def list_org_shelter_needs(
    organization_id: Annotated[str, Path(min_length=1)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[list[ShelterNeedResponse]]:
    data = service.list_needs_for_org(organization_id)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/organizations/{organization_id}/incoming-runs",
    response_model=APIResponse[list[DispatchRunResponse]],
    summary="List incoming volunteer runs headed to a shelter organization",
)
async def list_org_incoming_runs(
    organization_id: Annotated[str, Path(min_length=1)],
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[list[DispatchRunResponse]]:
    data = service.list_incoming_runs_for_shelter(organization_id, user.user_id)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/needs",
    response_model=APIResponse[list[ShelterNeedResponse]],
    summary="List active winter shelter needs prioritized by cold-wave temperature",
)
async def list_shelter_needs(
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
    status_filter: Annotated[str | None, Query(alias="status")] = "OPEN",
    city: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> APIResponse[list[ShelterNeedResponse]]:
    data = service.list_shelter_needs(status=status_filter, city=city, limit=limit)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/matches",
    response_model=APIResponse[list[DispatchMatchResponse]],
    summary="Compute scored collection-hub to shelter matches by distance & cold-wave severity",
)
async def get_dispatch_matches(
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
    city: str | None = None,
    vehicle_type: VehicleType = VehicleType.AUTO,
    limit: Annotated[int, Query(ge=1, le=50)] = 12,
) -> APIResponse[list[DispatchMatchResponse]]:
    data = service.compute_matches(city=city, vehicle_type=vehicle_type, limit=limit)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.post(
    "/claims",
    response_model=APIResponse[DispatchClaimResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Atomically claim partial donation quantity for a shelter need",
)
async def claim_pool_run(
    payload: DispatchClaimRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[DispatchClaimResponse]:
    data = service.claim_pool_run(user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.post(
    "/runs/{run_id}/verify-pickup",
    response_model=APIResponse[DispatchRunResponse],
    summary="Verify collection-hub pickup OTP and transition run to IN_TRANSIT",
)
async def verify_run_pickup(
    run_id: Annotated[str, Path(min_length=1)],
    payload: RunPickupVerifyRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[DispatchRunResponse]:
    data = service.verify_run_pickup(run_id, user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.post(
    "/runs/{run_id}/reroute",
    response_model=APIResponse[RunRerouteResponse],
    summary="Atomically reroute full or split surplus blankets to an alternate shelter",
)
async def reroute_run(
    run_id: Annotated[str, Path(min_length=1)],
    payload: RunRerouteRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[RunRerouteResponse]:
    data = service.reroute_run(run_id, user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.post(
    "/runs/{run_id}/verify-delivery",
    response_model=APIResponse[DispatchRunResponse],
    summary="Confirm shelter handoff PIN and proof object keys cleanly",
)
async def verify_run_delivery(
    run_id: Annotated[str, Path(min_length=1)],
    payload: RunDeliveryVerifyRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[DispatchRunResponse]:
    data = service.verify_run_delivery(run_id, user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/runs/me",
    response_model=APIResponse[list[DispatchRunResponse]],
    summary="List dispatch runs assigned to the authenticated volunteer",
)
async def list_my_runs(
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[list[DispatchRunResponse]]:
    data = service.list_my_runs(user.user_id)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/runs/{run_id}/route",
    response_model=APIResponse[DispatchRouteResponse],
    summary="Fetch pickup and destination points for the assigned volunteer",
)
async def get_dispatch_route(
    run_id: Annotated[str, Path(min_length=1)],
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[DispatchRouteResponse]:
    data = service.get_run_route(run_id, user.user_id)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/runs/{run_id}",
    response_model=APIResponse[DispatchRunResponse],
    summary="Fetch single dispatch run details for assigned volunteer or involved orgs",
)
async def get_dispatch_run(
    run_id: Annotated[str, Path(min_length=1)],
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[DispatchRunResponse]:
    data = service.get_run_for_actor(run_id, user.user_id)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.post(
    "/runs/{run_id}/cancel",
    response_model=APIResponse[DispatchRunResponse],
    summary="Atomically cancel an undelivered run and release donation + shelter stock",
)
async def cancel_dispatch_run(
    run_id: Annotated[str, Path(min_length=1)],
    payload: RunCancelRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[DispatchRunResponse]:
    data = service.cancel_run(run_id, user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.post(
    "/proofs/presign",
    response_model=APIResponse[PresignProofResponse],
    summary="Generate short-lived S3 PUT presigned URL for delivery photo proof",
)
async def presign_proof_upload(
    payload: PresignProofRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[PresignProofResponse]:
    data = service.presign_proof_upload(user.user_id, payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.post(
    "/weather/sync",
    response_model=APIResponse[WeatherSyncResponse],
    summary="Sync shelter minimum temperatures and escalate cold-wave priority",
)
async def sync_weather_priority(
    payload: WeatherSyncRequest,
    _authorized: Annotated[
        AuthenticatedUser,
        Depends(
            require_platform_role(
                PlatformRole.ORGANIZATION_ADMIN,
                PlatformRole.COLLECTION_MANAGER,
                PlatformRole.SHELTER_MANAGER,
                PlatformRole.PLATFORM_ADMIN,
            )
        ),
    ],
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
) -> APIResponse[WeatherSyncResponse]:
    data = service.sync_weather_priority(payload)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())


@router.get(
    "/events",
    response_model=APIResponse[list[DispatchEventResponse]],
    summary="List recent atomic dispatch custody and reroute telemetry events",
)
async def list_dispatch_events(
    service: Annotated[DispatchService, Depends(get_dispatch_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> APIResponse[list[DispatchEventResponse]]:
    data = service.list_recent_events(limit=limit)
    return APIResponse(success=True, data=data, request_id=request_id_ctx.get())
