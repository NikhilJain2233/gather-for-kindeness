"""Application-level RBAC, authentication dependencies, and organization isolation."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any

from fastapi import Depends, Path, Request

from app.core.exceptions import AuthenticationError, ForbiddenError
from app.core.security import TokenClaims, get_jwt_verifier
from app.repositories.organizations import OrganizationsRepository
from app.repositories.users import UsersRepository


class PlatformRole(StrEnum):
    """Supported platform and organization roles."""

    VOLUNTEER = "VOLUNTEER"
    ORGANIZATION_ADMIN = "ORGANIZATION_ADMIN"
    ORGANIZATION_MEMBER = "ORGANIZATION_MEMBER"
    COLLECTION_MANAGER = "COLLECTION_MANAGER"
    SHELTER_MANAGER = "SHELTER_MANAGER"
    PLATFORM_ADMIN = "PLATFORM_ADMIN"


ORGANIZATION_SCOPED_ROLES: frozenset[PlatformRole] = frozenset(
    {
        PlatformRole.ORGANIZATION_ADMIN,
        PlatformRole.ORGANIZATION_MEMBER,
        PlatformRole.COLLECTION_MANAGER,
        PlatformRole.SHELTER_MANAGER,
    }
)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Resolved authenticated user identity and server-verified platform roles."""

    user_id: str
    cognito_sub: str
    email: str | None
    email_verified: bool
    account_status: str
    platform_roles: frozenset[PlatformRole]
    token_use: str
    claims: dict[str, Any]

    def has_platform_role(self, role: PlatformRole) -> bool:
        return role in self.platform_roles


@dataclass(frozen=True, slots=True)
class OrganizationContext:
    """Verified user membership and role strictly scoped to one organization."""

    user: AuthenticatedUser
    organization_id: str
    membership_role: PlatformRole
    membership_status: str


def _extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if auth_header is None:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthenticationError("Invalid Authorization header format. Expected Bearer token.")
    return parts[1].strip()


def _resolve_platform_roles(
    user_record: dict[str, Any], token_claims: TokenClaims
) -> frozenset[PlatformRole]:
    roles: set[PlatformRole] = set()
    for raw_role in user_record.get("platform_roles", []):
        try:
            roles.add(PlatformRole(str(raw_role)))
        except ValueError:
            continue
    for group in token_claims.cognito_groups:
        try:
            roles.add(PlatformRole(group))
        except ValueError:
            continue
    if not roles:
        roles.add(PlatformRole.VOLUNTEER)
    return frozenset(roles)


def _authenticate_from_token(token: str) -> AuthenticatedUser:
    verifier = get_jwt_verifier()
    token_claims = verifier.verify_token(token)

    users_repo = UsersRepository()
    user_record = users_repo.ensure_user_for_cognito_sub(
        cognito_sub=token_claims.sub,
        email=token_claims.email,
        email_verified=token_claims.email_verified,
        default_roles=[PlatformRole.VOLUNTEER.value],
    )

    account_status = str(user_record.get("account_status", "ACTIVE"))
    if account_status != "ACTIVE":
        raise ForbiddenError("User account is not active.")

    # Explicit False in token claim overrides; otherwise require verified in token or DB record
    if token_claims.email_verified is False:
        email_verified = False
    elif token_claims.email_verified is True:
        email_verified = True
    else:
        email_verified = bool(user_record.get("email_verified", False))

    stored_email = user_record.get("email") or None
    return AuthenticatedUser(
        user_id=str(user_record["user_id"]),
        cognito_sub=token_claims.sub,
        email=token_claims.email or stored_email,
        email_verified=email_verified,
        account_status=account_status,
        platform_roles=_resolve_platform_roles(user_record, token_claims),
        token_use=token_claims.token_use,
        claims=token_claims.raw_claims,
    )


async def require_authenticated_user(request: Request) -> AuthenticatedUser:
    """FastAPI dependency requiring a valid Cognito JWT and active user identity."""
    token = _extract_bearer_token(request)
    if token is None:
        raise AuthenticationError("Authentication required.")
    return _authenticate_from_token(token)


# Semantic alias matching common FastAPI conventions
get_current_user = require_authenticated_user


async def get_optional_user(request: Request) -> AuthenticatedUser | None:
    """FastAPI dependency returning AuthenticatedUser if Bearer token is provided, else None.

    If an Authorization header IS provided, it must be valid; malformed or expired tokens
    still raise 401 rather than silently degrading to anonymous access.
    """
    token = _extract_bearer_token(request)
    if token is None:
        return None
    return _authenticate_from_token(token)


async def require_verified_user(
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
) -> AuthenticatedUser:
    """FastAPI dependency requiring an authenticated user with a verified email identity."""
    if not current_user.email_verified:
        raise ForbiddenError("Verified email identity is required for this action.")
    return current_user


def require_platform_role(*allowed_roles: PlatformRole):
    """Dependency factory enforcing that the user holds at least one allowed platform role."""
    if not allowed_roles:
        raise ValueError("At least one PlatformRole must be specified.")
    allowed_set = frozenset(allowed_roles)

    async def _dependency(
        current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    ) -> AuthenticatedUser:
        if not (current_user.platform_roles & allowed_set):
            raise ForbiddenError("Insufficient platform role permissions.")
        return current_user

    return _dependency


async def require_organization_membership(
    organization_id: Annotated[str, Path(..., min_length=1, max_length=128)],
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
) -> OrganizationContext:
    """Dependency enforcing active membership strictly scoped to `organization_id`."""
    orgs_repo = OrganizationsRepository()
    membership = orgs_repo.get_membership(
        organization_id=organization_id,
        user_id=current_user.user_id,
    )
    if membership is None or membership.get("membership_status") != "ACTIVE":
        raise ForbiddenError("Active organization membership is required.")

    try:
        role = PlatformRole(str(membership["membership_role"]))
    except ValueError as exc:
        raise ForbiddenError("Invalid organization membership role.") from exc

    return OrganizationContext(
        user=current_user,
        organization_id=organization_id,
        membership_role=role,
        membership_status=str(membership["membership_status"]),
    )


def require_organization_role(*allowed_roles: PlatformRole):
    """Dependency factory enforcing an organization-scoped role for `organization_id`."""
    if not allowed_roles:
        raise ValueError("At least one organization PlatformRole must be specified.")
    allowed_set = frozenset(allowed_roles)

    async def _dependency(
        org_ctx: Annotated[OrganizationContext, Depends(require_organization_membership)],
    ) -> OrganizationContext:
        if org_ctx.membership_role not in allowed_set:
            raise ForbiddenError(
                "Insufficient organization permissions for this action."
            )
        return org_ctx

    return _dependency

