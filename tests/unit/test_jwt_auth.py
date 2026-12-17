"""Unit tests for Cognito JWT signature, issuer, audience/client_id, exp, and claims."""

import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import CognitoJWTVerifier, JWKSClient
from tests.conftest import TEST_CLIENT_ID, TEST_KID, TEST_POOL_ID, TEST_REGION


@pytest.mark.unit
def test_missing_token_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/users/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


@pytest.mark.unit
def test_malformed_authorization_header_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/users/me", headers={"Authorization": "Basic abc123"})
    assert resp.status_code == 401


@pytest.mark.unit
def test_invalid_signature_returns_401(
    client: TestClient, test_settings: Settings
) -> None:
    rogue_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    forged = jwt.encode(
        {
            "sub": "sub-forged",
            "iss": f"https://cognito-idp.{TEST_REGION}.amazonaws.com/{TEST_POOL_ID}",
            "client_id": TEST_CLIENT_ID,
            "token_use": "access",
            "iat": now,
            "exp": now + 300,
        },
        rogue_key,
        algorithm="RS256",
        headers={"kid": TEST_KID},
    )
    resp = client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {forged}"}
    )
    assert resp.status_code == 401


@pytest.mark.unit
def test_expired_token_returns_401(client: TestClient, mint_jwt) -> None:
    expired = mint_jwt(exp_offset_seconds=-120)
    resp = client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {expired}"}
    )
    assert resp.status_code == 401
    assert "expired" in resp.json()["error"]["message"].lower()


@pytest.mark.unit
def test_incorrect_issuer_returns_401(client: TestClient, mint_jwt) -> None:
    wrong_iss = mint_jwt(
        iss="https://cognito-idp.us-west-2.amazonaws.com/us-west-2_EvilPool"
    )
    resp = client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {wrong_iss}"}
    )
    assert resp.status_code == 401


@pytest.mark.unit
def test_invalid_client_id_for_access_token_returns_401(
    client: TestClient, mint_jwt
) -> None:
    wrong_client = mint_jwt(token_use="access", client_id="wrong-client-id")
    resp = client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {wrong_client}"}
    )
    assert resp.status_code == 401


@pytest.mark.unit
def test_invalid_audience_for_id_token_rejected(
    test_settings: Settings, rsa_keypair, mint_jwt
) -> None:
    _, jwks_payload = rsa_keypair
    settings = Settings(
        **{
            **test_settings.model_dump(),
            "cognito_allowed_token_uses": ["id"],
        }
    )
    jwks_client = JWKSClient(settings.cognito_jwks_url, fetcher=lambda _u: jwks_payload)
    verifier = CognitoJWTVerifier(settings, jwks_client=jwks_client)

    bad_aud = mint_jwt(token_use="id", client_id=None, aud="wrong-audience")
    with pytest.raises(AuthenticationError, match="audience"):
        verifier.verify_token(bad_aud)

    good_aud = mint_jwt(token_use="id", client_id=None, aud=TEST_CLIENT_ID)
    claims = verifier.verify_token(good_aud)
    assert claims.sub == "cognito-sub-user-1"
    assert claims.token_use == "id"


@pytest.mark.unit
def test_invalid_token_use_returns_401(client: TestClient, mint_jwt) -> None:
    id_token_when_access_required = mint_jwt(
        token_use="id", client_id=None, aud=TEST_CLIENT_ID
    )
    resp = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {id_token_when_access_required}"},
    )
    assert resp.status_code == 401


@pytest.mark.unit
def test_jwks_caching_and_key_rotation(rsa_keypair) -> None:
    private_key_1, jwks_1 = rsa_keypair
    private_key_2 = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk_2 = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key_2.public_key()))
    jwk_2["kid"] = "rotated-key-2"

    fetch_count = 0

    def fetcher(_url: str) -> dict:
        nonlocal fetch_count
        fetch_count += 1
        if fetch_count == 1:
            return jwks_1
        return {"keys": [jwks_1["keys"][0], jwk_2]}

    jwks_client = JWKSClient(
        "https://example.com/jwks.json",
        cache_ttl_seconds=3600,
        min_refresh_interval_seconds=0,
        fetcher=fetcher,
    )
    # First lookup fetches once
    jwks_client.get_signing_key(TEST_KID)
    # Second lookup uses cache
    jwks_client.get_signing_key(TEST_KID)
    assert fetch_count == 1

    # Unknown kid triggers rotation refresh
    jwks_client.get_signing_key("rotated-key-2")
    assert fetch_count == 2


@pytest.mark.unit
def test_valid_authenticated_identity_provisions_user(
    client: TestClient, mint_jwt
) -> None:
    token = mint_jwt(sub="sub-valid-1", email="alice@blanketrun.org")
    # First authenticated access creates the default profile automatically.
    resp = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["data"]["email"] == "alice@blanketrun.org"


@pytest.mark.unit
def test_optional_user_allows_anonymous_but_rejects_bad_token(
    client: TestClient, mint_jwt
) -> None:
    # Anonymous request to public endpoint works
    resp = client.get("/api/v1/organizations")
    assert resp.status_code == 200

    # Invalid Bearer token on optional-auth endpoint still returns 401
    expired = mint_jwt(exp_offset_seconds=-60)
    resp_bad = client.get(
        "/api/v1/organizations", headers={"Authorization": f"Bearer {expired}"}
    )
    assert resp_bad.status_code == 401

