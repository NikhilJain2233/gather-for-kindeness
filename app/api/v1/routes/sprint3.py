"""Mission execution, proof submission and organization verification routes."""

from typing import Annotated

from boto3.dynamodb.conditions import Key
from fastapi import APIRouter, Depends, Query

from app.api.v1.routes.sprint2 import require_org_manager
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.core.logging import request_id_ctx
from app.core.rbac import AuthenticatedUser, require_authenticated_user
from app.repositories.sprint2 import MissionExecutionRepository, MissionsRepository
from app.schemas.common import APIResponse
from app.schemas.sprint3 import (
    ExecutionParticipationResponse,
    ProofCreateRequest,
    ProofResponse,
    ReviewRequest,
)

router = APIRouter(tags=["Sprint 3"])


def execution_repo() -> MissionExecutionRepository:
    return MissionExecutionRepository()


def participation_response(item: dict) -> ExecutionParticipationResponse:
    return ExecutionParticipationResponse(
        participation_id=str(item["participation_id"]),
        mission_id=str(item["mission_id"]),
        user_id=str(item["user_id"]),
        organization_id=str(item["organization_id"]),
        status=str(item["status"]),
        joined_at=str(item["joined_at"]),
        updated_at=str(item["updated_at"]),
        completed_at=item.get("completed_at"),
    )


def proof_response(item: dict) -> ProofResponse:
    return ProofResponse(
        proof_id=str(item["proof_id"]),
        mission_id=str(item["mission_id"]),
        participation_id=str(item["participation_id"]),
        user_id=str(item["user_id"]),
        description=str(item["description"]),
        evidence_urls=list(item.get("evidence_urls") or []),
        submitted_at=str(item["submitted_at"]),
        status=str(item["status"]),
        reviewer_id=item.get("reviewer_id"),
        reviewed_at=item.get("reviewed_at"),
        rejection_reason=item.get("rejection_reason"),
    )


@router.post(
    "/missions/{mission_id}/participations/{participation_id}/start",
    response_model=APIResponse[ExecutionParticipationResponse],
)
async def start_participation(
    mission_id: str,
    participation_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[MissionExecutionRepository, Depends(execution_repo)],
) -> APIResponse[ExecutionParticipationResponse]:
    item = repo.get_participation(mission_id, participation_id)
    if item is None:
        raise NotFoundError("Participation not found.")
    if item.get("user_id") != user.user_id:
        raise ForbiddenError("Only the participating volunteer can start this participation.")
    return APIResponse(
        success=True,
        data=participation_response(repo.transition_start(mission_id, user.user_id)),
        request_id=request_id_ctx.get(),
    )


@router.post(
    "/missions/{mission_id}/participations/{participation_id}/proof",
    response_model=APIResponse[ProofResponse],
)
@router.post(
    "/missions/{mission_id}/participations/{participation_id}/submit",
    response_model=APIResponse[ProofResponse],
)
async def submit_proof(
    mission_id: str,
    participation_id: str,
    payload: ProofCreateRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[MissionExecutionRepository, Depends(execution_repo)],
) -> APIResponse[ProofResponse]:
    participation = repo.get_participation(mission_id, participation_id)
    if participation is None:
        raise NotFoundError("Participation not found.")
    if participation.get("user_id") != user.user_id:
        raise ForbiddenError("Only the participating volunteer can submit proof.")
    item = repo.submit_proof(
        mission_id=mission_id,
        participation_id=participation_id,
        user_id=user.user_id,
        description=payload.description,
        evidence_urls=[str(v) for v in payload.evidence_urls],
    )
    return APIResponse(success=True, data=proof_response(item), request_id=request_id_ctx.get())


@router.get(
    "/missions/{mission_id}/participations/{participation_id}/proof",
    response_model=APIResponse[list[ProofResponse]],
)
async def get_proofs(
    mission_id: str,
    participation_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[MissionExecutionRepository, Depends(execution_repo)],
) -> APIResponse[list[ProofResponse]]:
    participation = repo.get_participation(mission_id, participation_id)
    if participation is None:
        raise NotFoundError("Participation not found.")
    if participation.get("user_id") != user.user_id:
        mission = MissionsRepository().get_by_id(mission_id)
        if mission is None:
            raise NotFoundError("Mission not found.")
        require_org_manager(str(mission["organization_id"]), user)
    return APIResponse(
        success=True,
        data=[proof_response(i) for i in repo.list_proofs(mission_id, participation_id)],
        request_id=request_id_ctx.get(),
    )


@router.get(
    "/organizations/{organization_id}/missions/{mission_id}/submissions",
    response_model=APIResponse[list[ProofResponse]],
)
async def organization_submissions(
    organization_id: str,
    mission_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[MissionExecutionRepository, Depends(execution_repo)],
) -> APIResponse[list[ProofResponse]]:
    mission = MissionsRepository().get_by_id(mission_id)
    if mission is None or mission.get("organization_id") != organization_id:
        raise NotFoundError("Mission not found in organization.")
    require_org_manager(organization_id, user)
    return APIResponse(
        success=True,
        data=[proof_response(i) for i in repo.list_submissions(mission_id)],
        request_id=request_id_ctx.get(),
    )


@router.post(
    "/missions/{mission_id}/participations/{participation_id}/review",
    response_model=APIResponse[ProofResponse],
)
async def review_submission(
    mission_id: str,
    participation_id: str,
    payload: ReviewRequest,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[MissionExecutionRepository, Depends(execution_repo)],
) -> APIResponse[ProofResponse]:
    if payload.decision == "REJECT" and not payload.rejection_reason:
        raise BadRequestError("rejection_reason is required when rejecting.")
    mission = MissionsRepository().get_by_id(mission_id)
    if mission is None:
        raise NotFoundError("Mission not found.")
    require_org_manager(str(mission["organization_id"]), user)
    participation = repo.get_participation(mission_id, participation_id)
    if participation is None:
        raise NotFoundError("Participation not found.")
    if participation.get("organization_id") != mission["organization_id"]:
        raise ForbiddenError("Participation does not belong to this mission.")
    return APIResponse(
        success=True,
        data=proof_response(
            repo.review(
                mission_id=mission_id,
                participation_id=participation_id,
                reviewer_id=user.user_id,
                decision=payload.decision,
                rejection_reason=payload.rejection_reason,
                review_notes=payload.review_notes,
            )
        ),
        request_id=request_id_ctx.get(),
    )


@router.get(
    "/missions/{mission_id}/participations/me",
    response_model=APIResponse[ExecutionParticipationResponse | None],
)
async def my_mission_participation(
    mission_id: str,
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    repo: Annotated[MissionExecutionRepository, Depends(execution_repo)],
) -> APIResponse[ExecutionParticipationResponse | None]:
    item = repo.get_participation_by_user(mission_id, user.user_id)
    return APIResponse(
        success=True,
        data=participation_response(item) if item else None,
        request_id=request_id_ctx.get(),
    )


@router.get("/users/me/missions/progress")
async def my_mission_progress(
    user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    repo = MissionExecutionRepository()
    resp = repo.table.query(
        IndexName="GSI1",
        KeyConditionExpression=Key("GSI1PK").eq(f"USER#{user.user_id}")
        & Key("GSI1SK").begins_with("MISSION#"),
        Limit=limit,
    )
    return APIResponse(
        success=True,
        data=[participation_response(i) for i in resp.get("Items", [])],
        request_id=request_id_ctx.get(),
    )
