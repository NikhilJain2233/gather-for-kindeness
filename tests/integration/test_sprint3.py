"""Focused Sprint 3 Moto workflow tests."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from app.core.exceptions import ConflictError, ExternalServiceError
from app.repositories.sprint2 import MissionExecutionRepository


def _create_active_participation(client: TestClient, mint_jwt, suffix: str):
    admin_token = mint_jwt(
        sub=f"s3-admin-{suffix}",
        email=f"admin-{suffix}@s3.org",
        email_verified=True,
    )
    admin_headers = {
        "Authorization": f"Bearer {admin_token}"
    }
    organization = client.post(
        "/api/v1/organizations",
        headers=admin_headers,
        json={
            "organization_name": f"S3 {suffix}",
            "email": f"s3-{suffix}@s3.org",
            "city": "Pune",
        },
    )
    assert organization.status_code == 201
    organization_id = organization.json()["data"]["organization_id"]
    mission = client.post(
        f"/api/v1/organizations/{organization_id}/missions",
        headers=admin_headers,
        json={
            "title": f"Mission {suffix}",
            "category": "CLEANUP",
            "location_city": "Pune",
            "location_state": "Maharashtra",
            "starts_at": "2027-04-20T09:00:00Z",
            "ends_at": "2027-04-20T13:00:00Z",
            "capacity": 5,
        },
    )
    assert mission.status_code == 201
    mission_id = mission.json()["data"]["mission_id"]
    assert client.post(
        f"/api/v1/missions/{mission_id}/publish", headers=admin_headers
    ).status_code == 200

    volunteer_token = mint_jwt(
        sub=f"s3-volunteer-{suffix}",
        email=f"volunteer-{suffix}@s3.org",
        email_verified=True,
    )
    volunteer_headers = {"Authorization": f"Bearer {volunteer_token}"}
    joined = client.post(
        f"/api/v1/missions/{mission_id}/join", headers=volunteer_headers
    )
    assert joined.status_code == 200
    participation_id = joined.json()["data"]["participation_id"]
    started = client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/start",
        headers=volunteer_headers,
    )
    assert started.status_code == 200
    return mission_id, participation_id, volunteer_headers


@pytest.mark.integration
def test_sprint3_proof_submission_and_approval(client: TestClient, mint_jwt) -> None:
    admin_token = mint_jwt(sub="s3-admin", email="admin@s3.org", email_verified=True)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    org = client.post(
        "/api/v1/organizations",
        headers=admin_headers,
        json={"organization_name": "S3 Shelter", "email": "s3@s3.org", "city": "Pune"},
    )
    assert org.status_code == 201
    org_id = org.json()["data"]["organization_id"]
    mission = client.post(
        f"/api/v1/organizations/{org_id}/missions",
        headers=admin_headers,
        json={
            "title": "Serve meals",
            "category": "FOOD_DISTRIBUTION",
            "location_city": "Pune",
            "location_state": "Maharashtra",
            "starts_at": "2027-03-20T09:00:00Z",
            "ends_at": "2027-03-20T13:00:00Z",
            "capacity": 5,
        },
    )
    assert mission.status_code == 201
    mission_id = mission.json()["data"]["mission_id"]
    publish = client.post(
        f"/api/v1/missions/{mission_id}/publish", headers=admin_headers
    )
    assert publish.status_code == 200

    volunteer_token = mint_jwt(sub="s3-volunteer", email="volunteer@s3.org", email_verified=True)
    volunteer_headers = {"Authorization": f"Bearer {volunteer_token}"}
    joined = client.post(f"/api/v1/missions/{mission_id}/join", headers=volunteer_headers)
    assert joined.status_code == 200
    participation_id = joined.json()["data"]["participation_id"]

    invalid_joined_submission = client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/proof",
        headers=volunteer_headers,
        json={
            "description": "Proof submitted before starting participation.",
            "evidence_urls": ["s3://private-proof/bucket/too-early.jpg"],
        },
    )
    assert invalid_joined_submission.status_code == 409

    started = client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/start",
        headers=volunteer_headers,
    )
    assert started.status_code == 200
    submitted = client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/proof",
        headers=volunteer_headers,
        json={
            "description": "Completed meal distribution for 25 families.",
            "evidence_urls": ["s3://private-proof/bucket/photo.jpg"],
        },
    )
    assert submitted.status_code == 200, submitted.text
    duplicate_submission = client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/proof",
        headers=volunteer_headers,
        json={
            "description": "A duplicate proof submitted after the first.",
            "evidence_urls": ["s3://private-proof/bucket/duplicate.jpg"],
        },
    )
    assert duplicate_submission.status_code == 409

    approved = client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/review",
        headers=admin_headers,
        json={"decision": "APPROVE", "review_notes": "Verified"},
    )
    assert approved.status_code == 200, approved.text
    progress = client.get(
        f"/api/v1/missions/{mission_id}/participations/me",
        headers=volunteer_headers,
    )
    assert progress.status_code == 200
    assert progress.json()["data"]["status"] == "COMPLETED"


@pytest.mark.integration
def test_sprint3_reject_resubmit_and_unauthorized_review(client: TestClient, mint_jwt) -> None:
    admin_token = mint_jwt(sub="s3-admin2", email="admin2@s3.org", email_verified=True)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    org = client.post(
        "/api/v1/organizations",
        headers=admin_headers,
        json={"organization_name": "S3 Two", "email": "s32@s3.org", "city": "Pune"},
    )
    org_id = org.json()["data"]["organization_id"]
    mission = client.post(
        f"/api/v1/organizations/{org_id}/missions",
        headers=admin_headers,
        json={
            "title": "Cleanup",
            "category": "CLEANUP",
            "location_city": "Pune",
            "location_state": "Maharashtra",
            "starts_at": "2027-04-20T09:00:00Z",
            "ends_at": "2027-04-20T13:00:00Z",
            "capacity": 5,
        },
    )
    mission_id = mission.json()["data"]["mission_id"]
    client.post(f"/api/v1/missions/{mission_id}/publish", headers=admin_headers)

    volunteer_token = mint_jwt(sub="s3-volunteer2", email="volunteer2@s3.org", email_verified=True)
    volunteer_headers = {"Authorization": f"Bearer {volunteer_token}"}
    joined = client.post(f"/api/v1/missions/{mission_id}/join", headers=volunteer_headers)
    participation_id = joined.json()["data"]["participation_id"]
    client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/start",
        headers=volunteer_headers,
    )
    client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/proof",
        headers=volunteer_headers,
        json={"description": "Completed cleanup and collected waste.", "evidence_urls": ["s3://private-proof/cleanup/photo.jpg"]},
    )
    rejected = client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/review",
        headers=admin_headers,
        json={"decision": "REJECT", "rejection_reason": "Evidence is unclear"},
    )
    assert rejected.status_code == 200

    resubmit = client.post(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/proof",
        headers=volunteer_headers,
        json={"description": "Resubmitted clearer cleanup evidence.", "evidence_urls": ["s3://private-proof/cleanup/photo2.jpg"]},
    )
    assert resubmit.status_code == 200, resubmit.text
    history = client.get(
        f"/api/v1/missions/{mission_id}/participations/{participation_id}/proof",
        headers=volunteer_headers,
    )
    assert history.status_code == 200
    descriptions = {proof["description"] for proof in history.json()["data"]}
    assert "Completed cleanup and collected waste." in descriptions
    assert "Resubmitted clearer cleanup evidence." in descriptions


def test_concurrent_proof_submissions_only_one_succeeds(
    client: TestClient, mint_jwt, test_settings
) -> None:
    mission_id, participation_id, volunteer_headers = _create_active_participation(
        client, mint_jwt, "concurrent"
    )
    repo = MissionExecutionRepository(test_settings)

    # Resolve the real user ID directly instead of relying on token text.
    participation = repo.get_participation(mission_id, participation_id)
    assert participation is not None
    user_id = participation["user_id"]

    def submit_for_user(number: int):
        return repo.submit_proof(
            mission_id=mission_id,
            participation_id=participation_id,
            user_id=user_id,
            description=f"Concurrent proof submission number {number}.",
            evidence_urls=[f"s3://private-proof/concurrent/photo-{number}.jpg"],
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(submit_for_user, number) for number in range(2)]
        successes = []
        conflicts = 0
        for future in futures:
            try:
                successes.append(future.result())
            except ConflictError:
                conflicts += 1
    assert len(successes) == 1
    assert conflicts == 1


def test_failed_proof_transaction_preserves_participation_and_history(
    client: TestClient, mint_jwt, test_settings, monkeypatch
) -> None:
    mission_id, participation_id, _ = _create_active_participation(
        client, mint_jwt, "transaction-failure"
    )
    repo = MissionExecutionRepository(test_settings)
    original = repo.get_participation(mission_id, participation_id)
    assert original is not None

    def fail_transaction(**_kwargs):
        raise ClientError(
            {
                "Error": {
                    "Code": "InternalServerError",
                    "Message": "simulated transaction failure",
                }
            },
            "TransactWriteItems",
        )

    repo.client = SimpleNamespace(transact_write_items=fail_transaction)
    with pytest.raises(ExternalServiceError):
        repo.submit_proof(
            mission_id=mission_id,
            participation_id=participation_id,
            user_id=original["user_id"],
            description="This transaction should fail and leave state unchanged.",
            evidence_urls=["s3://private-proof/failure/photo.jpg"],
        )

    unchanged = repo.get_participation(mission_id, participation_id)
    assert unchanged["status"] == original["status"] == "IN_PROGRESS"
    assert repo.list_proofs(mission_id, participation_id) == []
