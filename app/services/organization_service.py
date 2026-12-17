"""Organization and membership business logic."""

from __future__ import annotations

from typing import Any

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.rbac import AuthenticatedUser
from app.repositories.organizations import OrganizationsRepository
from app.repositories.users import UsersRepository
from app.schemas.organization import (
    OrganizationCreateRequest,
    OrganizationMemberCreateRequest,
    OrganizationMemberResponse,
    OrganizationResponse,
    OrganizationUpdateRequest,
)


class OrganizationService:
    """Coordinates organization creation, metadata updates, and scoped memberships."""

    def __init__(
        self,
        settings: Settings | None = None,
        orgs_repo: OrganizationsRepository | None = None,
        users_repo: UsersRepository | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.orgs_repo = orgs_repo or OrganizationsRepository(self.settings)
        self.users_repo = users_repo or UsersRepository(self.settings)

    @staticmethod
    def _to_org_response(record: dict[str, Any]) -> OrganizationResponse:
        return OrganizationResponse(
            organization_id=str(record["organization_id"]),
            name=str(record.get("name") or record["organization_name"]),
            organization_name=str(record["organization_name"]),
            slug=str(record["slug"]),
            description=record.get("description"),
            logo_url=record.get("logo_url"),
            organization_type=str(record.get("organization_type", "OTHER")),
            email=record.get("email"),
            city=record.get("city"),
            state=record.get("state"),
            verification_status=str(record["verification_status"]),
            created_by=str(record.get("created_by") or record.get("created_by_user_id")),
            created_at=str(record["created_at"]),
            updated_at=str(record["updated_at"]),
        )

    @staticmethod
    def _to_member_response(record: dict[str, Any]) -> OrganizationMemberResponse:
        return OrganizationMemberResponse(
            organization_id=str(record["organization_id"]),
            user_id=str(record["user_id"]) if record.get("user_id") else None,
            email=str(record["email"]) if record.get("email") else None,
            membership_role=str(record["membership_role"]),
            membership_status=str(record["membership_status"]),
            joined_at=str(record["joined_at"]) if record.get("joined_at") else None,
        )

    def create_organization(
        self, current_user: AuthenticatedUser, payload: OrganizationCreateRequest
    ) -> OrganizationResponse:
        """Create a PENDING organization and assign creator as ORGANIZATION_ADMIN."""
        org_record, _ = self.orgs_repo.create_organization_with_admin(
            organization_name=payload.organization_name or payload.name or "",
            slug=payload.slug,
            organization_type=payload.organization_type.value,
            description=payload.description,
            logo_url=payload.logo_url,
            email=str(payload.email) if payload.email else None,
            city=payload.city,
            state=payload.state,
            creator_user_id=current_user.user_id,
        )
        return self._to_org_response(org_record)

    def get_organization(self, organization_id: str) -> OrganizationResponse:
        """Retrieve an organization by ID."""
        org_record = self.orgs_repo.get_organization_by_id(organization_id)
        if org_record is None:
            raise NotFoundError("Organization not found.")
        return self._to_org_response(org_record)

    def find_organizations(
        self,
        *,
        name_prefix: str | None = None,
        verification_status: str | None = None,
        city: str | None = None,
        limit: int = 25,
    ) -> list[OrganizationResponse]:
        """Search organizations via DynamoDB GSIs (no table scans)."""
        items = self.orgs_repo.find_organizations(
            name_prefix=name_prefix,
            verification_status=verification_status,
            city=city,
            limit=limit,
        )
        return [self._to_org_response(item) for item in items]

    def update_organization(
        self, organization_id: str, payload: OrganizationUpdateRequest
    ) -> OrganizationResponse:
        """Update mutable metadata for an organization."""
        current_org = self.orgs_repo.get_organization_by_id(organization_id)
        if current_org is None:
            raise NotFoundError("Organization not found.")

        updates = payload.model_dump(exclude_unset=True)
        if "email" in updates and updates["email"] is not None:
            updates["email"] = str(updates["email"])

        updated_org = self.orgs_repo.update_organization(
            organization_id=organization_id,
            current_org=current_org,
            updates=updates,
        )
        return self._to_org_response(updated_org)

    def add_member(
        self, organization_id: str, payload: OrganizationMemberCreateRequest
    ) -> OrganizationMemberResponse:
        """Add an existing active user to an organization without duplicates."""
        if payload.user_id is None:
            membership = self.orgs_repo.create_pending_membership(
                organization_id=organization_id,
                email=str(payload.email).strip().lower(),
                membership_role=payload.membership_role.value,
            )
            return self._to_member_response(membership)

        target_user = self.users_repo.get_user_by_id(payload.user_id)
        if target_user is None or target_user.get("account_status") != "ACTIVE":
            raise NotFoundError("Target user not found.")

        membership = self.orgs_repo.create_membership(
            organization_id=organization_id,
            user_id=payload.user_id,
            membership_role=payload.membership_role.value,
            membership_status="ACTIVE",
        )
        return self._to_member_response(membership)

    def list_members(self, organization_id: str) -> list[OrganizationMemberResponse]:
        """List all members belonging to an organization."""
        org_record = self.orgs_repo.get_organization_by_id(organization_id)
        if org_record is None:
            raise NotFoundError("Organization not found.")

        members = self.orgs_repo.list_organization_members(organization_id)
        return [self._to_member_response(member) for member in members]

    def list_user_organizations(
        self, user_id: str
    ) -> list[OrganizationMemberResponse]:
        """List all organization memberships held by a user."""
        memberships = self.orgs_repo.list_organizations_for_user(user_id)
        return [self._to_member_response(m) for m in memberships]

    def update_member_role(
        self, organization_id: str, user_id: str, membership_role: str
    ) -> OrganizationMemberResponse:
        membership = self.orgs_repo.get_membership(
            organization_id=organization_id, user_id=user_id
        )
        if membership is None:
            raise NotFoundError("Organization membership not found.")
        if (
            membership.get("membership_role") == "ORGANIZATION_ADMIN"
            and membership_role != "ORGANIZATION_ADMIN"
            and self.orgs_repo.count_active_admins(organization_id) <= 1
        ):
            raise ForbiddenError("The last organization administrator cannot be demoted.")
        updated = self.orgs_repo.update_membership_role(
            organization_id=organization_id,
            user_id=user_id,
            membership_role=membership_role,
        )
        return self._to_member_response(updated)

    def remove_member(self, organization_id: str, user_id: str) -> None:
        membership = self.orgs_repo.get_membership(
            organization_id=organization_id, user_id=user_id
        )
        if membership is None:
            raise NotFoundError("Organization membership not found.")
        if (
            membership.get("membership_role") == "ORGANIZATION_ADMIN"
            and self.orgs_repo.count_active_admins(organization_id) <= 1
        ):
            raise ForbiddenError("The last organization administrator cannot be removed.")
        self.orgs_repo.delete_membership(
            organization_id=organization_id, user_id=user_id
        )

