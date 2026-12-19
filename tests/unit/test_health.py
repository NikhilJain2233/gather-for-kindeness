"""Unit tests for health check, docs exposure, and error handling."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.unit
def test_health_check_returns_non_sensitive_status(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "healthy"
    assert body["data"]["service"] == "Blanket Run API"
    assert body["data"]["environment"] == "local"
    assert "timestamp" in body["data"]
    # Ensure no sensitive AWS resource identifiers leak
    serialized = resp.text.lower()
    assert "dynamodb" not in serialized
    assert "arn:" not in serialized
    assert "user_pool" not in serialized


@pytest.mark.unit
def test_docs_enabled_in_local_and_disabled_in_production() -> None:
    local_settings = Settings(environment="local")
    assert local_settings.is_docs_enabled is True
    local_app = create_app(local_settings)
    local_client = TestClient(local_app)
    assert local_client.get("/docs").status_code == 200
    assert local_client.get("/openapi.json").status_code == 200

    prod_settings = Settings(
        environment="production",
        cors_origins=["https://app.blanketrun.org"],
    )
    assert prod_settings.is_docs_enabled is False
    prod_app = create_app(prod_settings)
    prod_client = TestClient(prod_app)
    assert prod_client.get("/docs").status_code == 404
    assert prod_client.get("/openapi.json").status_code == 404


@pytest.mark.unit
def test_wildcard_cors_rejected_in_production() -> None:
    with pytest.raises(ValueError, match="Wildcard"):
        Settings(environment="production", cors_origins=["*"])


@pytest.mark.unit
def test_unexpected_exception_does_not_leak_traceback(aws_env: Settings) -> None:
    app = create_app(aws_env)

    @app.get("/api/v1/_test-boom")
    async def boom():
        raise RuntimeError("sensitive internal DB detail xyz")

    tc = TestClient(app, raise_server_exceptions=False)
    resp = tc.get("/api/v1/_test-boom")
    assert resp.status_code == 500
    body = resp.json()
    assert body["success"] is False
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "sensitive internal" not in resp.text
    assert "Traceback" not in resp.text


@pytest.mark.unit
def test_comma_separated_env_list_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,https://demo.amplify.app")
    monkeypatch.setenv("AVATAR_ALLOWED_HOSTS", "cdn.blanketrun.org,s3.amazonaws.com")
    monkeypatch.setenv("COGNITO_ALLOWED_TOKEN_USES", '["access"]')
    settings = Settings()
    assert settings.cors_origins == [
        "http://localhost:3000",
        "https://demo.amplify.app",
    ]
    assert settings.avatar_allowed_hosts == [
        "cdn.blanketrun.org",
        "s3.amazonaws.com",
    ]
    assert settings.cognito_allowed_token_uses == ["access"]

