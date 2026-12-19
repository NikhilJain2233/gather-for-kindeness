"""User and UserProfile schemas with strict public/private field separation."""

import re
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{2,29}$")
RESERVED_USERNAMES = frozenset(
    {
        "admin",
        "administrator",
        "root",
        "system",
        "me",
        "api",
        "null",
        "undefined",
        "support",
        "help",
        "blanketrun",
        "moderator",
    }
)

ContributionRole = Literal["VOLUNTEER_RUNNER", "DONATION_SORTER", "SHELTER_SUPPORT"]
AvatarKey = Literal["runner-fox", "warm-owl", "night-ranger", "winter-bear"]


def validate_username_value(value: str) -> str:
    cleaned = value.strip()
    if not USERNAME_PATTERN.match(cleaned):
        raise ValueError(
            "Username must be 3-30 characters, start with an alphanumeric character, "
            "and contain only letters, numbers, '.', '_', or '-'."
        )
    if cleaned.lower() in RESERVED_USERNAMES:
        raise ValueError("This username is reserved and cannot be used.")
    return cleaned


def validate_avatar_reference_syntax(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 512:
        raise ValueError("Avatar reference exceeds maximum length of 512 characters.")
    if ".." in cleaned or any(ch.isspace() for ch in cleaned):
        raise ValueError("Avatar reference contains invalid characters.")

    # Allow S3 key reference (avatars/<user_id>/<filename>)
    if cleaned.startswith("avatars/"):
        return cleaned

    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(
            "Avatar URL must be an https:// URL or an S3 avatars/ object reference."
        )
    return cleaned


def validate_interests_list(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in values:
        tag = item.strip()
        if not tag:
            continue
        if len(tag) > 40:
            raise ValueError("Each interest must be at most 40 characters.")
        lower = tag.lower()
        if lower not in seen:
            seen.add(lower)
            cleaned.append(tag)
    if len(cleaned) > 20:
        raise ValueError("At most 20 interests are allowed.")
    return cleaned


class UserProfileCreateRequest(BaseModel):
    """Input payload for POST /api/v1/users/profile."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=100)
    username: str = Field(..., min_length=3, max_length=30)
    bio: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=512)
    profile_image: str | None = Field(default=None, max_length=512)
    interests: list[str] = Field(default_factory=list, max_length=20)
    contribution_role: ContributionRole | None = None
    avatar_key: AvatarKey | None = None

    @field_validator("full_name", "bio", "city", "state", "country", mode="before")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @field_validator("username")
    @classmethod
    def _validate_username(cls, value: str) -> str:
        return validate_username_value(value)

    @field_validator("avatar_url", "profile_image")
    @classmethod
    def _validate_avatar(cls, value: str | None) -> str | None:
        return validate_avatar_reference_syntax(value)

    @field_validator("interests")
    @classmethod
    def _validate_interests(cls, values: list[str]) -> list[str]:
        return validate_interests_list(values)


class UserProfileUpdateRequest(BaseModel):
    """Input payload for PATCH /api/v1/users/me."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    username: str | None = Field(default=None, min_length=3, max_length=30)
    bio: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=512)
    profile_image: str | None = Field(default=None, max_length=512)
    interests: list[str] | None = Field(default=None, max_length=20)
    contribution_role: ContributionRole | None = None
    avatar_key: AvatarKey | None = None

    @field_validator("full_name", "bio", "city", "state", "country", mode="before")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @field_validator("username")
    @classmethod
    def _validate_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_username_value(value)

    @field_validator("avatar_url", "profile_image")
    @classmethod
    def _validate_avatar(cls, value: str | None) -> str | None:
        return validate_avatar_reference_syntax(value)

    @field_validator("interests")
    @classmethod
    def _validate_interests(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        return validate_interests_list(values)


class PrivateUserProfileResponse(BaseModel):
    """Authenticated owner's full profile view (GET /api/v1/users/me)."""

    user_id: str
    email: str | None = None
    email_verified: bool
    account_status: str
    platform_roles: list[str]
    full_name: str
    username: str
    bio: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    avatar_url: str | None = None
    profile_image: str | None = None
    interests: list[str] = Field(default_factory=list)
    contribution_role: ContributionRole | None = None
    avatar_key: AvatarKey | None = None
    created_at: str
    updated_at: str


class PublicUserProfileResponse(BaseModel):
    """Public profile view (GET /api/v1/users/{user_id}).

    Intentionally excludes email, cognito_sub, account_status, and internal flags.
    """

    full_name: str
    username: str
    bio: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    avatar_url: str | None = None
    profile_image: str | None = None
    interests: list[str] = Field(default_factory=list)
    contribution_role: ContributionRole | None = None
    avatar_key: AvatarKey | None = None
    created_at: str

