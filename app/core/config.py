"""Central environment-based configuration for Blanket Run."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application metadata
    app_name: str = "Blanket Run API"
    app_version: str = "0.1.0"
    environment: Literal["local", "dev", "staging", "production"] = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Documentation exposure (deliberately disabled in production unless explicitly enabled)
    docs_enabled: bool | None = None

    # CORS configuration
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:8000"]
    )

    # AWS Region
    aws_region: str = "us-east-1"

    # Amazon Cognito
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""
    cognito_client_secret: str | None = None
    cognito_allowed_token_uses: Annotated[
        list[Literal["access", "id"]], NoDecode
    ] = Field(default_factory=lambda: ["access"])
    cognito_jwks_cache_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    cognito_jwt_leeway_seconds: int = Field(default=30, ge=0, le=300)

    # Amazon DynamoDB
    dynamodb_endpoint_url: str | None = None
    dynamodb_users_table: str = "blanket-run-local-users"
    dynamodb_user_profiles_table: str = "blanket-run-local-user-profiles"
    dynamodb_organizations_table: str = "blanket-run-local-organizations"
    dynamodb_organization_memberships_table: str = (
        "blanket-run-local-organization-memberships"
    )
    dynamodb_donations_table: str = "blanket-run-local-donations"
    dynamodb_missions_table: str = "blanket-run-local-missions"
    dynamodb_mission_participations_table: str = (
        "blanket-run-local-mission-participations"
    )

    # Avatar validation
    avatar_allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["cdn.blanketrun.org", "s3.amazonaws.com"]
    )

    # Phase 2+ Infrastructure preparation identifiers (non-secret)
    s3_media_bucket: str | None = None
    sqs_notifications_queue_url: str | None = None
    sqs_processing_queue_url: str | None = None
    sns_alerts_topic_arn: str | None = None

    # Cold-wave triage & Open-Meteo weather thresholds
    weather_api_base_url: str = "https://api.open-meteo.com/v1/forecast"
    cold_wave_critical_temp_c: float = 7.5
    cold_wave_high_temp_c: float = 12.0

    @field_validator(
        "dynamodb_endpoint_url",
        "cognito_client_secret",
        "s3_media_bucket",
        "sqs_notifications_queue_url",
        "sqs_processing_queue_url",
        "sns_alerts_topic_arn",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator(
        "cors_origins",
        "avatar_allowed_hosts",
        "cognito_allowed_token_uses",
        mode="before",
    )
    @classmethod
    def _parse_str_list(cls, value: list[str] | str) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                return [str(v).strip() for v in parsed if str(v).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _validate_cors_origins(cls, origins: list[str], info) -> list[str]:
        cleaned = [origin.strip() for origin in origins if origin and origin.strip()]
        env = info.data.get("environment", "local")
        if env == "production" and "*" in cleaned:
            raise ValueError("Wildcard '*' CORS origin is forbidden in production.")
        return cleaned

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_docs_enabled(self) -> bool:
        """Enable Swagger/OpenAPI docs in non-production by default; disable in production."""
        if self.docs_enabled is not None:
            if self.is_production and self.docs_enabled:
                # Production docs require deliberate opt-in via DOCS_ENABLED=true
                return True
            return self.docs_enabled
        return not self.is_production

    @property
    def cognito_issuer(self) -> str:
        return (
            f"https://cognito-idp.{self.aws_region}.amazonaws.com/"
            f"{self.cognito_user_pool_id}"
        )

    @property
    def cognito_jwks_url(self) -> str:
        return f"{self.cognito_issuer}/.well-known/jwks.json"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
