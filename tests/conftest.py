"""Shared pytest fixtures: RSA JWKS keys, JWT minting, Moto DynamoDB tables, and TestClient."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any

import boto3
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from moto import mock_aws

from app.core.config import Settings, get_settings
from app.core.security import CognitoJWTVerifier, JWKSClient, reset_jwt_verifier_cache
from app.db.dynamodb import reset_dynamodb_clients
from app.main import create_app

TEST_REGION = "us-east-1"
TEST_POOL_ID = "us-east-1_TestPool123"
TEST_CLIENT_ID = "testclientid1234567890"
TEST_KID = "test-rsa-key-1"


@pytest.fixture(scope="session")
def rsa_keypair() -> tuple[Any, dict[str, Any]]:
    """Generate an RSA keypair and corresponding Cognito-style JWK for JWT tests."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = TEST_KID
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"
    return private_key, {"keys": [public_jwk]}


@pytest.fixture()
def test_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Configure deterministic test settings and clear caches."""
    monkeypatch.setenv("ENVIRONMENT", "local")
    monkeypatch.setenv("AWS_REGION", TEST_REGION)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("COGNITO_USER_POOL_ID", TEST_POOL_ID)
    monkeypatch.setenv("COGNITO_CLIENT_ID", TEST_CLIENT_ID)
    monkeypatch.setenv("COGNITO_ALLOWED_TOKEN_USES", '["access"]')
    monkeypatch.setenv("DYNAMODB_USERS_TABLE", "blanket-run-test-users")
    monkeypatch.setenv("DYNAMODB_USER_PROFILES_TABLE", "blanket-run-test-user-profiles")
    monkeypatch.setenv("DYNAMODB_ORGANIZATIONS_TABLE", "blanket-run-test-organizations")
    monkeypatch.setenv(
        "DYNAMODB_ORGANIZATION_MEMBERSHIPS_TABLE",
        "blanket-run-test-organization-memberships",
    )
    monkeypatch.setenv("DYNAMODB_DONATIONS_TABLE", "blanket-run-test-donations")
    monkeypatch.setenv("DYNAMODB_MISSIONS_TABLE", "blanket-run-test-missions")
    monkeypatch.setenv(
        "DYNAMODB_MISSION_PARTICIPATIONS_TABLE",
        "blanket-run-test-mission-participations",
    )
    monkeypatch.delenv("DYNAMODB_ENDPOINT_URL", raising=False)

    get_settings.cache_clear()
    reset_dynamodb_clients()
    reset_jwt_verifier_cache()
    settings = get_settings()
    yield settings
    get_settings.cache_clear()
    reset_dynamodb_clients()
    reset_jwt_verifier_cache()


def _create_test_tables(settings: Settings) -> None:
    client = boto3.client("dynamodb", region_name=settings.aws_region)
    table_defs = [
        {
            "TableName": settings.dynamodb_users_table,
            "AttributeDefinitions": [
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": settings.dynamodb_user_profiles_table,
            "AttributeDefinitions": [
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": settings.dynamodb_organizations_table,
            "AttributeDefinitions": [
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
                {"AttributeName": "GSI2PK", "AttributeType": "S"},
                {"AttributeName": "GSI2SK", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "GSI2",
                    "KeySchema": [
                        {"AttributeName": "GSI2PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI2SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": settings.dynamodb_organization_memberships_table,
            "AttributeDefinitions": [
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": settings.dynamodb_donations_table,
            "AttributeDefinitions": [
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
                {"AttributeName": "GSI2PK", "AttributeType": "S"},
                {"AttributeName": "GSI2SK", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "GSI2",
                    "KeySchema": [
                        {"AttributeName": "GSI2PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI2SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": settings.dynamodb_missions_table,
            "AttributeDefinitions": [
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
                {"AttributeName": "GSI2PK", "AttributeType": "S"},
                {"AttributeName": "GSI2SK", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "GSI2",
                    "KeySchema": [
                        {"AttributeName": "GSI2PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI2SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": settings.dynamodb_mission_participations_table,
            "AttributeDefinitions": [
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
                {"AttributeName": "GSI2PK", "AttributeType": "S"},
                {"AttributeName": "GSI2SK", "AttributeType": "S"},
            ],
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "GSI2",
                    "KeySchema": [
                        {"AttributeName": "GSI2PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI2SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
    ]
    for td in table_defs:
        client.create_table(**td)


@pytest.fixture()
def aws_env(
    test_settings: Settings,
    rsa_keypair: tuple[Any, dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Settings]:
    """Spin up Moto DynamoDB tables and inject JWKS verifier."""
    _, jwks_payload = rsa_keypair
    jwks_client = JWKSClient(
        test_settings.cognito_jwks_url,
        fetcher=lambda _url: jwks_payload,
    )
    verifier = CognitoJWTVerifier(test_settings, jwks_client=jwks_client)
    monkeypatch.setattr("app.core.rbac.get_jwt_verifier", lambda: verifier)

    with mock_aws():
        _create_test_tables(test_settings)
        reset_dynamodb_clients()
        yield test_settings


@pytest.fixture()
def client(aws_env: Settings) -> Iterator[TestClient]:
    """FastAPI TestClient backed by isolated Moto DynamoDB tables."""
    app = create_app(aws_env)
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def mint_jwt(rsa_keypair: tuple[Any, dict[str, Any]]):
    """Factory fixture to mint signed Cognito-compatible JWTs for tests."""
    private_key, _ = rsa_keypair

    def _mint(
        *,
        sub: str = "cognito-sub-user-1",
        email: str | None = "volunteer@blanketrun.org",
        email_verified: bool | None = True,
        token_use: str = "access",
        client_id: str | None = TEST_CLIENT_ID,
        aud: str | None = None,
        iss: str = f"https://cognito-idp.{TEST_REGION}.amazonaws.com/{TEST_POOL_ID}",
        exp_offset_seconds: int = 3600,
        kid: str = TEST_KID,
        groups: list[str] | None = None,
        extra_claims: dict[str, Any] | None = None,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "sub": sub,
            "iss": iss,
            "iat": now,
            "exp": now + exp_offset_seconds,
            "token_use": token_use,
        }
        if token_use == "access" and client_id is not None:
            payload["client_id"] = client_id
        if aud is not None:
            payload["aud"] = aud
        if email is not None:
            payload["email"] = email
        if email_verified is not None:
            payload["email_verified"] = email_verified
        if groups is not None:
            payload["cognito:groups"] = groups
        if extra_claims:
            payload.update(extra_claims)

        return jwt.encode(
            payload,
            private_key,
            algorithm="RS256",
            headers={"kid": kid},
        )

    return _mint

