"""User profile business logic with strict public/private field separation."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.rbac import AuthenticatedUser
from app.repositories.users import UsersRepository
from app.schemas.user import (
    PrivateUserProfileResponse,
    PublicUserProfileResponse,
    UserProfileCreateRequest,
    UserProfileUpdateRequest,
)


class UserService:
    """Handles profile creation, updates, avatar validation, and visibility filtering."""

    def __init__(
        self,
        settings: Settings | None = None,
        users_repo: UsersRepository | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.users_repo = users_repo or UsersRepository(self.settings)

    def _validate_avatar_reference(self, avatar_url: str | None, user_id: str) -> None:
        """Ensure avatar reference belongs to the user's S3 prefix or an allowed HTTPS host."""
        if avatar_url is None:
            return
        if avatar_url.startswith("avatars/"):
            expected_prefix = f"avatars/{user_id}/"
            if not avatar_url.startswith(expected_prefix) or len(avatar_url) <= len(
                expected_prefix
            ):
                raise BadRequestError(
                    "S3 avatar key must be scoped to your own user directory."
                )
            return

        parsed = urlparse(avatar_url)
        host = (parsed.hostname or "").lower()
        allowed_hosts = {h.lower() for h in self.settings.avatar_allowed_hosts}
        if allowed_hosts and host not in allowed_hosts:
            raise BadRequestError("Avatar URL host is not in the allowed media domains.")

    @staticmethod
    def _to_private_response(
        user_record: dict[str, Any],
        profile_record: dict[str, Any],
        current_user: AuthenticatedUser,
    ) -> PrivateUserProfileResponse:
        return PrivateUserProfileResponse(
            user_id=str(user_record["user_id"]),
            email=current_user.email or user_record.get("email") or None,
            email_verified=current_user.email_verified,
            account_status=str(user_record.get("account_status", "ACTIVE")),
            platform_roles=sorted(role.value for role in current_user.platform_roles),
            full_name=str(profile_record["full_name"]),
            username=str(profile_record["username"]),
            bio=profile_record.get("bio"),
            city=profile_record.get("city"),
            state=profile_record.get("state"),
            country=profile_record.get("country"),
            avatar_url=profile_record.get("avatar_url"),
            profile_image=profile_record.get("profile_image") or profile_record.get("avatar_url"),
            interests=list(profile_record.get("interests") or []),
            contribution_role=profile_record.get("contribution_role"),
            avatar_key=profile_record.get("avatar_key"),
            created_at=str(profile_record["created_at"]),
            updated_at=str(profile_record["updated_at"]),
        )

    @staticmethod
    def _to_public_response(profile_record: dict[str, Any]) -> PublicUserProfileResponse:
        return PublicUserProfileResponse(
            full_name=str(profile_record["full_name"]),
            username=str(profile_record["username"]),
            bio=profile_record.get("bio"),
            city=profile_record.get("city"),
            state=profile_record.get("state"),
            country=profile_record.get("country"),
            avatar_url=profile_record.get("avatar_url"),
            profile_image=profile_record.get("profile_image") or profile_record.get("avatar_url"),
            interests=list(profile_record.get("interests") or []),
            contribution_role=profile_record.get("contribution_role"),
            avatar_key=profile_record.get("avatar_key"),
            created_at=str(profile_record["created_at"]),
        )

    def create_profile(
        self, current_user: AuthenticatedUser, payload: UserProfileCreateRequest
    ) -> PrivateUserProfileResponse:
        """Create a profile associated with the authenticated Cognito user."""
        image_reference = payload.profile_image or payload.avatar_url
        self._validate_avatar_reference(image_reference, current_user.user_id)

        user_record = self.users_repo.get_user_by_id(current_user.user_id)
        if user_record is None:
            raise NotFoundError("User identity record not found.")

        existing = self.users_repo.get_profile_by_user_id(current_user.user_id)
        if existing is not None:
            if (
                existing.get("full_name") == payload.full_name.strip()
                and existing.get("username") == payload.username
                and existing.get("contribution_role") == payload.contribution_role
                and existing.get("avatar_key") == payload.avatar_key
            ):
                return self._to_private_response(user_record, existing, current_user)
            raise ConflictError("A profile already exists for this user.")

        try:
            profile_record = self.users_repo.create_profile(
                user_id=current_user.user_id,
                full_name=payload.full_name,
                username=payload.username,
                bio=payload.bio,
                city=payload.city,
                state=payload.state,
                country=payload.country,
                avatar_url=image_reference,
                interests=payload.interests,
                contribution_role=payload.contribution_role,
                avatar_key=payload.avatar_key,
            )
        except ConflictError:
            profile_record = self.users_repo.get_profile_by_user_id(current_user.user_id)
            if profile_record is None:
                raise
            if (
                profile_record.get("full_name") == payload.full_name.strip()
                and profile_record.get("username") == payload.username
                and profile_record.get("contribution_role") == payload.contribution_role
                and profile_record.get("avatar_key") == payload.avatar_key
            ):
                return self._to_private_response(user_record, profile_record, current_user)
            raise
        return self._to_private_response(user_record, profile_record, current_user)

    def get_my_profile(
        self, current_user: AuthenticatedUser
    ) -> PrivateUserProfileResponse:
        """Retrieve the authenticated user's private profile."""
        user_record = self.users_repo.get_user_by_id(current_user.user_id)
        if user_record is None:
            raise NotFoundError("User identity record not found.")

        profile_record = self.users_repo.get_profile_by_user_id(current_user.user_id)
        if profile_record is None:
            seed_username = "user-" + current_user.user_id.lower().replace("_", "-")[:24]
            seed_full_name = (
                (current_user.email or "").split("@")[0].replace(".", " ").title()
                or "User"
            )
            try:
                profile_record = self.users_repo.create_profile(
                    user_id=current_user.user_id,
                    full_name=seed_full_name,
                    username=seed_username,
                )
            except ConflictError:
                profile_record = self.users_repo.get_profile_by_user_id(current_user.user_id)
                if profile_record is None:
                    raise

        return self._to_private_response(user_record, profile_record, current_user)

    def update_my_profile(
        self, current_user: AuthenticatedUser, payload: UserProfileUpdateRequest
    ) -> PrivateUserProfileResponse:
        """Update only allowed profile fields for the authenticated user."""
        user_record = self.users_repo.get_user_by_id(current_user.user_id)
        if user_record is None:
            raise NotFoundError("User identity record not found.")

        current_profile = self.users_repo.get_profile_by_user_id(current_user.user_id)
        if current_profile is None:
            raise NotFoundError("User profile has not been created yet.")

        updates = payload.model_dump(exclude_unset=True)
        if "avatar_url" in updates or "profile_image" in updates:
            image_reference = updates.get("profile_image") or updates.get("avatar_url")
            self._validate_avatar_reference(image_reference, current_user.user_id)
            if "profile_image" in updates:
                updates["avatar_url"] = updates["profile_image"]

        updated_profile = self.users_repo.update_profile(
            user_id=current_user.user_id,
            current_profile=current_profile,
            updates=updates,
        )
        return self._to_private_response(user_record, updated_profile, current_user)

    def get_public_profile(self, user_id: str) -> PublicUserProfileResponse:
        """Return strictly public profile fields for a target active user."""
        user_record = self.users_repo.get_user_by_id(user_id)
        if user_record is None or user_record.get("account_status") != "ACTIVE":
            raise NotFoundError("User profile not found.")

        profile_record = self.users_repo.get_profile_by_user_id(user_id)
        if profile_record is None:
            raise NotFoundError("User profile not found.")

        return self._to_public_response(profile_record)

