"""Integration tests for User Profile service and DynamoDB persistence."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.repositories.users import UsersRepository


@pytest.mark.integration
def test_user_profile_lifecycle_and_public_private_separation(
    client: TestClient, aws_env: Settings, mint_jwt
) -> None:
    token_alice = mint_jwt(
        sub="sub-alice",
        email="alice@blanketrun.org",
        email_verified=True,
    )
    headers_alice = {"Authorization": f"Bearer {token_alice}"}

    # 1. Create profile
    create_resp = client.post(
        "/api/v1/users/profile",
        headers=headers_alice,
        json={
            "full_name": "Alice Kind",
            "username": "alice_kind",
            "bio": "Winter shelter volunteer",
            "city": "Chicago",
            "state": "IL",
            "country": "USA",
            "avatar_url": "https://cdn.blanketrun.org/avatars/alice.png",
            "interests": ["blankets", "logistics", "Blankets"],
            "contribution_role": "VOLUNTEER_RUNNER",
            "avatar_key": "runner-fox",
        },
    )
    assert create_resp.status_code == 201
    profile = create_resp.json()["data"]
    assert profile["email"] == "alice@blanketrun.org"
    assert profile["username"] == "alice_kind"
    assert profile["platform_roles"] == ["VOLUNTEER"]
    assert profile["interests"] == ["blankets", "logistics"]
    assert profile["contribution_role"] == "VOLUNTEER_RUNNER"
    assert profile["avatar_key"] == "runner-fox"
    alice_user_id = profile["user_id"]

    # 2. Duplicate profile creation prevented (409)
    dup_profile_resp = client.post(
        "/api/v1/users/profile",
        headers=headers_alice,
        json={"full_name": "Alice Again", "username": "alice_two"},
    )
    assert dup_profile_resp.status_code == 409

    # 3. Duplicate username prevented for another user (409, case-insensitive)
    token_bob = mint_jwt(sub="sub-bob", email="bob@blanketrun.org", email_verified=True)
    headers_bob = {"Authorization": f"Bearer {token_bob}"}
    dup_username_resp = client.post(
        "/api/v1/users/profile",
        headers=headers_bob,
        json={"full_name": "Bob Copy", "username": "ALICE_KIND"},
    )
    assert dup_username_resp.status_code == 409

    # 4. Get own private profile
    me_resp = client.get("/api/v1/users/me", headers=headers_alice)
    assert me_resp.status_code == 200
    assert me_resp.json()["data"]["email"] == "alice@blanketrun.org"

    # 5. Update own profile (including atomic username swap)
    patch_resp = client.patch(
        "/api/v1/users/me",
        headers=headers_alice,
        json={
            "username": "alice_v2",
            "city": "Minneapolis",
            "contribution_role": "SHELTER_SUPPORT",
            "avatar_key": "winter-bear",
        },
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["username"] == "alice_v2"
    assert patch_resp.json()["data"]["city"] == "Minneapolis"
    assert patch_resp.json()["data"]["contribution_role"] == "SHELTER_SUPPORT"
    assert patch_resp.json()["data"]["avatar_key"] == "winter-bear"

    # Old username lock was released cleanly, so Bob can now claim alice_kind
    bob_create = client.post(
        "/api/v1/users/profile",
        headers=headers_bob,
        json={"full_name": "Bob Helper", "username": "alice_kind"},
    )
    assert bob_create.status_code == 201

    # 6. Public profile endpoint hides email and internal identifiers
    public_resp = client.get(f"/api/v1/users/{alice_user_id}", headers=headers_bob)
    assert public_resp.status_code == 200
    public_data = public_resp.json()["data"]
    assert public_data["username"] == "alice_v2"
    assert public_data["full_name"] == "Alice Kind"
    assert "email" not in public_data
    assert "cognito_sub" not in public_data
    assert "user_id" not in public_data
    assert "platform_roles" not in public_data
    assert "account_status" not in public_data

    # 7. Lookup by username via GSI1 works without scan
    repo = UsersRepository(aws_env)
    found = repo.get_profile_by_username("ALICE_V2")
    assert found is not None
    assert found["user_id"] == alice_user_id


@pytest.mark.integration
def test_unauthorized_profile_modification_and_avatar_validation(
    client: TestClient, mint_jwt
) -> None:
    token = mint_jwt(sub="sub-sec-1", email="sec@blanketrun.org", email_verified=True)
    headers = {"Authorization": f"Bearer {token}"}

    # Unauthenticated update fails
    assert client.patch("/api/v1/users/me", json={"bio": "hack"}).status_code == 401

    # Injecting protected fields like platform_roles or user_id fails validation (422)
    inject_resp = client.post(
        "/api/v1/users/profile",
        headers=headers,
        json={
            "full_name": "Attacker",
            "username": "attacker1",
            "platform_roles": ["PLATFORM_ADMIN"],
        },
    )
    assert inject_resp.status_code == 422

    # Invalid avatar scheme rejected
    bad_avatar_scheme = client.post(
        "/api/v1/users/profile",
        headers=headers,
        json={
            "full_name": "User One",
            "username": "user_one_valid",
            "avatar_url": "http://insecure.example.com/pic.png",
        },
    )
    assert bad_avatar_scheme.status_code == 422

    # Untrusted avatar host rejected
    bad_avatar_host = client.post(
        "/api/v1/users/profile",
        headers=headers,
        json={
            "full_name": "User One",
            "username": "user_one_valid",
            "avatar_url": "https://evil.attacker.com/pic.png",
        },
    )
    assert bad_avatar_host.status_code == 400

    # Cross-user S3 avatar key prefix rejected
    bad_s3_prefix = client.post(
        "/api/v1/users/profile",
        headers=headers,
        json={
            "full_name": "User One",
            "username": "user_one_valid",
            "avatar_url": "avatars/another-users-id/avatar.png",
        },
    )
    assert bad_s3_prefix.status_code == 400

