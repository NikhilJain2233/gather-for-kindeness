"""Unit tests for RBAC dependencies: platform roles, verified identity, org isolation."""

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.error_handlers import register_exception_handlers
from app.core.rbac import (
    AuthenticatedUser,
    OrganizationContext,
    PlatformRole,
    require_organization_membership,
    require_organization_role,
    require_platform_role,
    require_verified_user,
)
from app.repositories.organizations import OrganizationsRepository
from app.repositories.users import UsersRepository


@pytest.mark.unit
def test_require_verified_user_rejects_unverified(
    aws_env: Settings, mint_jwt
) -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/verified-only")
    async def verified_only(user: AuthenticatedUser = Depends(require_verified_user)):
        return {"user_id": user.user_id}

    tc = TestClient(app)

    unverified_token = mint_jwt(sub="sub-unverified", email_verified=False)
    resp = tc.get(
        "/verified-only", headers={"Authorization": f"Bearer {unverified_token}"}
    )
    assert resp.status_code == 403

    verified_token = mint_jwt(sub="sub-verified", email_verified=True)
    resp_ok = tc.get(
        "/verified-only", headers={"Authorization": f"Bearer {verified_token}"}
    )
    assert resp_ok.status_code == 200


@pytest.mark.unit
def test_require_platform_role_enforces_server_roles(
    aws_env: Settings, mint_jwt
) -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/admin-only")
    async def admin_only(
        user: AuthenticatedUser = Depends(
            require_platform_role(PlatformRole.PLATFORM_ADMIN)
        ),
    ):
        return {"user_id": user.user_id}

    tc = TestClient(app)

    volunteer_token = mint_jwt(sub="sub-vol")
    resp = tc.get("/admin-only", headers={"Authorization": f"Bearer {volunteer_token}"})
    assert resp.status_code == 403

    # Elevate user role in DynamoDB (never via client request body)
    users_repo = UsersRepository(aws_env)
    admin_user = users_repo.create_user(
        cognito_sub="sub-plat-admin",
        email="admin@blanketrun.org",
        email_verified=True,
        platform_roles=[PlatformRole.VOLUNTEER.value, PlatformRole.PLATFORM_ADMIN.value],
    )
    admin_token = mint_jwt(sub="sub-plat-admin", email="admin@blanketrun.org")
    resp_ok = tc.get("/admin-only", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp_ok.status_code == 200
    assert resp_ok.json()["user_id"] == admin_user["user_id"]


@pytest.mark.unit
def test_organization_role_isolation_between_orgs(
    aws_env: Settings, mint_jwt
) -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/orgs/{organization_id}/member-area")
    async def member_area(
        ctx: OrganizationContext = Depends(require_organization_membership),
    ):
        return {"org_id": ctx.organization_id, "role": ctx.membership_role.value}

    @app.post("/orgs/{organization_id}/admin-area")
    async def admin_area(
        ctx: OrganizationContext = Depends(
            require_organization_role(PlatformRole.ORGANIZATION_ADMIN)
        ),
    ):
        return {"org_id": ctx.organization_id, "role": ctx.membership_role.value}

    users_repo = UsersRepository(aws_env)
    orgs_repo = OrganizationsRepository(aws_env)

    user_a = users_repo.create_user(
        cognito_sub="sub-multi-org",
        email="multi@blanketrun.org",
        email_verified=True,
    )
    other_owner = users_repo.create_user(
        cognito_sub="sub-other-owner",
        email="owner@blanketrun.org",
        email_verified=True,
    )

    org_a, _ = orgs_repo.create_organization_with_admin(
        organization_name="Warm Hearts Org A",
        description="Org A",
        email="a@org.org",
        city="Denver",
        creator_user_id=user_a["user_id"],
    )
    org_b, _ = orgs_repo.create_organization_with_admin(
        organization_name="Warm Coats Org B",
        description="Org B",
        email="b@org.org",
        city="Boston",
        creator_user_id=other_owner["user_id"],
    )
    # User A is only ORGANIZATION_MEMBER in Org B
    orgs_repo.create_membership(
        organization_id=org_b["organization_id"],
        user_id=user_a["user_id"],
        membership_role=PlatformRole.ORGANIZATION_MEMBER.value,
    )

    tc = TestClient(app)
    token_a = mint_jwt(sub="sub-multi-org", email="multi@blanketrun.org")
    headers = {"Authorization": f"Bearer {token_a}"}

    # Admin in Org A
    resp_admin_a = tc.post(
        f"/orgs/{org_a['organization_id']}/admin-area", headers=headers
    )
    assert resp_admin_a.status_code == 200
    resp_member_a = tc.get(
        f"/orgs/{org_a['organization_id']}/member-area", headers=headers
    )
    assert resp_member_a.status_code == 200

    # Member (not admin) in Org B -> member area allowed, admin area forbidden (403)
    resp_member_b = tc.get(
        f"/orgs/{org_b['organization_id']}/member-area", headers=headers
    )
    assert resp_member_b.status_code == 200
    resp_admin_b = tc.post(
        f"/orgs/{org_b['organization_id']}/admin-area", headers=headers
    )
    assert resp_admin_b.status_code == 403

    # Non-existent / unjoined Org C -> forbidden (403)
    assert tc.get("/orgs/org-does-not-exist/member-area", headers=headers).status_code == 403

