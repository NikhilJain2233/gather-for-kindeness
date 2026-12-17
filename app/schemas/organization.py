"""Organization and OrganizationMembership Pydantic schemas."""

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.rbac import ORGANIZATION_SCOPED_ROLES, PlatformRole


class OrganizationType(StrEnum):
    NGO = "NGO"
    SHELTER = "SHELTER"
    COMMUNITY = "COMMUNITY"
    NON_PROFIT = "NON_PROFIT"
    OTHER = "OTHER"


class OrganizationCreateRequest(BaseModel):
    """Input payload for POST /api/v1/organizations."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    organization_name: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    logo_url: str | None = Field(default=None, max_length=512)
    organization_type: OrganizationType = OrganizationType.OTHER
    email: EmailStr | None = None
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)

    @field_validator("name", "organization_name", "description", "city", "state", mode="before")
    @classmethod
    def _strip_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @field_validator("slug")
    @classmethod
    def _validate_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        slug = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError("slug must contain lowercase letters, numbers, and hyphens.")
        return slug

    @model_validator(mode="after")
    def _resolve_name(self):
        if not self.name and not self.organization_name:
            raise ValueError("name is required")
        if not self.name:
            self.name = self.organization_name
        if not self.organization_name:
            self.organization_name = self.name
        if not self.slug:
            self.slug = re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")
        return self


class OrganizationUpdateRequest(BaseModel):
    """Input payload for PATCH /api/v1/organizations/{organization_id}."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    organization_name: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    logo_url: str | None = Field(default=None, max_length=512)
    organization_type: OrganizationType | None = None
    email: EmailStr | None = None
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)

    @field_validator("name", "organization_name", "description", "city", "state", mode="before")
    @classmethod
    def _strip_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value


class OrganizationResponse(BaseModel):
    """Organization representation."""

    organization_id: str
    name: str
    organization_name: str | None = None
    slug: str
    description: str | None = None
    logo_url: str | None = None
    organization_type: str
    email: str | None = None
    city: str | None = None
    state: str | None = None
    verification_status: str
    created_by: str
    created_at: str
    updated_at: str


class OrganizationMemberCreateRequest(BaseModel):
    """Input payload for POST /api/v1/organizations/{organization_id}/members."""

    model_config = ConfigDict(extra="forbid")

    user_id: str | None = Field(default=None, min_length=1, max_length=128)
    email: EmailStr | None = None
    membership_role: PlatformRole = PlatformRole.ORGANIZATION_MEMBER

    @model_validator(mode="after")
    def _require_target(self):
        if not self.user_id and not self.email:
            raise ValueError("user_id or email is required")
        return self

    @field_validator("user_id")
    @classmethod
    def _strip_user_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("user_id must not be empty.")
        return cleaned

    @field_validator("membership_role")
    @classmethod
    def _validate_org_role(cls, role: PlatformRole) -> PlatformRole:
        if role not in ORGANIZATION_SCOPED_ROLES:
            raise ValueError(
                f"Role '{role.value}' is not valid for organization membership."
            )
        return role


class OrganizationMemberResponse(BaseModel):
    """Organization membership representation."""

    organization_id: str
    user_id: str | None = None
    email: str | None = None
    membership_role: str
    membership_status: str
    joined_at: str | None = None


class OrganizationMemberUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    membership_role: PlatformRole

