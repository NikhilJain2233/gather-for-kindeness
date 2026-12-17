"""Unit tests for Cognito-delegated authentication endpoints using Moto."""

from unittest.mock import MagicMock

import boto3
import pytest
from fastapi.testclient import TestClient

from app.api.v1.routes.auth import get_auth_service
from app.core.config import Settings
from app.main import create_app
from app.repositories.users import UsersRepository
from app.services.auth_service import AuthService


@pytest.mark.unit
def test_cognito_register_verify_login_refresh_and_reset_password(
    aws_env: Settings,
) -> None:
    cognito = boto3.client("cognito-idp", region_name=aws_env.aws_region)
    pool = cognito.create_user_pool(
        PoolName="blanket-run-test-pool",
        UsernameAttributes=["email"],
        AutoVerifiedAttributes=["email"],
    )
    pool_id = pool["UserPool"]["Id"]
    client_resp = cognito.create_user_pool_client(
        UserPoolId=pool_id,
        ClientName="test-client",
        GenerateSecret=False,
        ExplicitAuthFlows=[
            "ALLOW_USER_PASSWORD_AUTH",
            "ALLOW_REFRESH_TOKEN_AUTH",
            "ALLOW_USER_SRP_AUTH",
        ],
    )
    client_id = client_resp["UserPoolClient"]["ClientId"]

    updated_settings = Settings(
        **{
            **aws_env.model_dump(),
            "cognito_user_pool_id": pool_id,
            "cognito_client_id": client_id,
        }
    )
    auth_service = AuthService(
        settings=updated_settings,
        cognito_client=cognito,
        users_repo=UsersRepository(updated_settings),
    )
    app = create_app(updated_settings)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    tc = TestClient(app)

    # 1. Register
    reg_resp = tc.post(
        "/api/v1/auth/register",
        json={"email": "helper@blanketrun.org", "password": "StrongPass!123"},
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()["data"]
    assert reg_data["user_id"]

    # Duplicate registration fails with 409
    dup_resp = tc.post(
        "/api/v1/auth/register",
        json={"email": "helper@blanketrun.org", "password": "StrongPass!123"},
    )
    assert dup_resp.status_code == 409

    # 2. Confirm user (simulate email verification)
    cognito.admin_confirm_sign_up(
        UserPoolId=pool_id,
        Username="helper@blanketrun.org",
    )

    # 3. Login
    login_resp = tc.post(
        "/api/v1/auth/login",
        json={"email": "helper@blanketrun.org", "password": "StrongPass!123"},
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()["data"]
    assert tokens["access_token"]
    assert tokens["refresh_token"]

    # 4. Refresh
    refresh_resp = tc.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_resp.status_code == 200
    assert refresh_resp.json()["data"]["access_token"]

    # 5. Forgot password (must not leak unknown accounts)
    forgot_resp = tc.post(
        "/api/v1/auth/forgot-password",
        json={"email": "unknown@blanketrun.org"},
    )
    assert forgot_resp.status_code == 200


@pytest.mark.unit
def test_logout_and_revoke_require_auth_and_call_cognito(
    aws_env: Settings, mint_jwt
) -> None:
    mock_cognito = MagicMock()
    auth_service = AuthService(
        settings=aws_env,
        cognito_client=mock_cognito,
        users_repo=UsersRepository(aws_env),
    )
    app = create_app(aws_env)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    tc = TestClient(app)

    # Unauthenticated logout rejected
    assert tc.post("/api/v1/auth/logout").status_code == 401

    token = mint_jwt(sub="sub-logout-1")
    logout_resp = tc.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logout_resp.status_code == 200
    mock_cognito.global_sign_out.assert_called_once_with(AccessToken=token)

    revoke_resp = tc.post(
        "/api/v1/auth/revoke",
        headers={"Authorization": f"Bearer {token}"},
        json={"refresh_token": "sample-refresh-token-value"},
    )
    assert revoke_resp.status_code == 200
    mock_cognito.revoke_token.assert_called_once()

