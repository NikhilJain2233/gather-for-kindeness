"""Integration tests for Organizations, Memberships, and Cross-Org Isolation."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.repositories.organizations import OrganizationsRepository


@pytest.mark.integration
def test_organization_lifecycle_membership_and_isolation(
    client: TestClient, aws_env: Settings, mint_jwt
) -> None:
    token_alice = mint_jwt(sub="sub-org-alice", email="alice@org.org", email_verified=True)
    token_bob = mint_jwt(sub="sub-org-bob", email="bob@org.org", email_verified=True)
    token_charlie = mint_jwt(
        sub="sub-org-charlie", email="charlie@org.org", email_verified=True
    )

    h_alice = {"Authorization": f"Bearer {token_alice}"}
    h_bob = {"Authorization": f"Bearer {token_bob}"}
    h_charlie = {"Authorization": f"Bearer {token_charlie}"}

    # Provision Bob and Charlie user records via profile creation
    bob_prof = client.post(
        "/api/v1/users/profile",
        headers=h_bob,
        json={"full_name": "Bob Member", "username": "bob_member"},
    )
    assert bob_prof.status_code == 201
    bob_user_id = bob_prof.json()["data"]["user_id"]

    charlie_prof = client.post(
        "/api/v1/users/profile",
        headers=h_charlie,
        json={"full_name": "Charlie Outsider", "username": "charlie_out"},
    )
    assert charlie_prof.status_code == 201
    charlie_user_id = charlie_prof.json()["data"]["user_id"]

    # 1. Alice creates Org A (initially PENDING; Alice becomes ORGANIZATION_ADMIN)
    org_a_resp = client.post(
        "/api/v1/organizations",
        headers=h_alice,
        json={
            "organization_name": "Northside Blanket Shelter",
            "description": "Distributing winter blankets across Chicago",
            "email": "contact@northside.org",
            "city": "Chicago",
        },
    )
    assert org_a_resp.status_code == 201
    org_a = org_a_resp.json()["data"]
    assert org_a["verification_status"] == "PENDING"
    org_a_id = org_a["organization_id"]

    # 2. Bob creates Org B (Bob is admin in Org B, NOT in Org A)
    org_b_resp = client.post(
        "/api/v1/organizations",
        headers=h_bob,
        json={
            "organization_name": "Southside Coat Drive",
            "description": "Coats and blankets",
            "email": "info@southside.org",
            "city": "Chicago",
        },
    )
    assert org_b_resp.status_code == 201
    org_b_id = org_b_resp.json()["data"]["organization_id"]

    # 3. Alice adds Bob to Org A as ORGANIZATION_MEMBER
    add_bob = client.post(
        f"/api/v1/organizations/{org_a_id}/members",
        headers=h_alice,
        json={"user_id": bob_user_id, "membership_role": "ORGANIZATION_MEMBER"},
    )
    assert add_bob.status_code == 201
    assert add_bob.json()["data"]["membership_role"] == "ORGANIZATION_MEMBER"

    # 4. Duplicate membership prevented (409)
    dup_bob = client.post(
        f"/api/v1/organizations/{org_a_id}/members",
        headers=h_alice,
        json={"user_id": bob_user_id, "membership_role": "COLLECTION_MANAGER"},
    )
    assert dup_bob.status_code == 409

    # 5. Organization isolation:
    # Bob is ORGANIZATION_ADMIN in Org B, but only ORGANIZATION_MEMBER in Org A ->
    # Bob CANNOT update Org A or add members to Org A (403)
    bob_patch_a = client.patch(
        f"/api/v1/organizations/{org_a_id}",
        headers=h_bob,
        json={"description": "Hijacked"},
    )
    assert bob_patch_a.status_code == 403

    bob_add_charlie_to_a = client.post(
        f"/api/v1/organizations/{org_a_id}/members",
        headers=h_bob,
        json={"user_id": charlie_user_id, "membership_role": "ORGANIZATION_MEMBER"},
    )
    assert bob_add_charlie_to_a.status_code == 403

    # Alice (admin of Org A) CAN update Org A
    alice_patch_a = client.patch(
        f"/api/v1/organizations/{org_a_id}",
        headers=h_alice,
        json={"city": "Evanston"},
    )
    assert alice_patch_a.status_code == 200
    assert alice_patch_a.json()["data"]["city"] == "Evanston"

    # Cannot self-approve verification_status (422 extra="forbid")
    verify_bypass = client.patch(
        f"/api/v1/organizations/{org_a_id}",
        headers=h_alice,
        json={"verification_status": "VERIFIED"},
    )
    assert verify_bypass.status_code == 422

    # 6. Listing members:
    # Bob (member of Org A) can list Org A members
    bob_list_a = client.get(
        f"/api/v1/organizations/{org_a_id}/members", headers=h_bob
    )
    assert bob_list_a.status_code == 200
    assert len(bob_list_a.json()["data"]) == 2

    # Charlie (outsider) CANNOT list Org A members (403)
    charlie_list_a = client.get(
        f"/api/v1/organizations/{org_a_id}/members", headers=h_charlie
    )
    assert charlie_list_a.status_code == 403

    # 7. Listing organizations for a user via GSI1
    bob_orgs = client.get("/api/v1/users/me/organizations", headers=h_bob)
    assert bob_orgs.status_code == 200
    org_ids = {item["organization_id"] for item in bob_orgs.json()["data"]}
    assert org_ids == {org_a_id, org_b_id}

    # 8. Finding organizations via GSI1 (name prefix) & GSI2 (status + city) without scan
    search_name = client.get("/api/v1/organizations", params={"name_prefix": "northside"})
    assert search_name.status_code == 200
    assert len(search_name.json()["data"]) == 1
    assert search_name.json()["data"][0]["organization_id"] == org_a_id

    search_status_city = client.get(
        "/api/v1/organizations",
        params={"verification_status": "PENDING", "city": "Chicago"},
    )
    assert search_status_city.status_code == 200
    assert len(search_status_city.json()["data"]) == 1
    assert search_status_city.json()["data"][0]["organization_id"] == org_b_id

    search_city_only = client.get(
        "/api/v1/organizations",
        params={"city": "chicago"},
    )
    assert search_city_only.status_code == 200
    assert len(search_city_only.json()["data"]) == 1
    assert search_city_only.json()["data"][0]["organization_id"] == org_b_id

    # Direct repository check confirms non-existent target user returns 404
    missing_member = client.post(
        f"/api/v1/organizations/{org_a_id}/members",
        headers=h_alice,
        json={"user_id": "nonexistent-user-id", "membership_role": "ORGANIZATION_MEMBER"},
    )
    assert missing_member.status_code == 404

    _ = OrganizationsRepository(aws_env)

