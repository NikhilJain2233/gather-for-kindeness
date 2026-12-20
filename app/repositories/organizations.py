"""DynamoDB repository for Organizations and OrganizationMemberships tables."""

from __future__ import annotations

import uuid
import re
from datetime import UTC, datetime
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, ExternalServiceError, NotFoundError
from app.core.logging import get_logger
from app.db.dynamodb import (
    extract_transaction_cancellation_reasons,
    get_dynamodb_clients,
    is_conditional_check_failed,
    serialize_item,
)

logger = get_logger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class OrganizationsRepository:
    """Data access layer for `Organizations` and `OrganizationMemberships` tables."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client, self.resource = get_dynamodb_clients(self.settings)
        self.orgs_table = self.resource.Table(self.settings.dynamodb_organizations_table)
        self.memberships_table = self.resource.Table(
            self.settings.dynamodb_organization_memberships_table
        )

    @property
    def orgs_table_name(self) -> str:
        return self.settings.dynamodb_organizations_table

    @property
    def memberships_table_name(self) -> str:
        return self.settings.dynamodb_organization_memberships_table

    # ------------------------------------------------------------------
    # Organizations table operations
    # ------------------------------------------------------------------

    def get_organization_by_id(self, organization_id: str) -> dict[str, Any] | None:
        """Fetch organization metadata by ID (GetItem)."""
        try:
            resp = self.orgs_table.get_item(
                Key={"PK": f"ORG#{organization_id}", "SK": "METADATA"}
            )
            return resp.get("Item")
        except ClientError as exc:
            logger.error(
                "DynamoDB get_organization_by_id failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to fetch organization.") from exc

    def create_organization_with_admin(
        self,
        *,
        organization_name: str,
        slug: str | None = None,
        organization_type: str = "OTHER",
        description: str | None,
        logo_url: str | None = None,
        email: str | None,
        city: str | None,
        state: str | None = None,
        creator_user_id: str,
        organization_id: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Atomically create a PENDING Organization and creator's admin membership."""
        org_id = organization_id or str(uuid.uuid4())
        now = _utc_now_iso()
        name_clean = organization_name.strip()
        name_lower = name_clean.lower()
        city_clean = (city or "").strip()
        city_lower = city_clean.lower()
        slug_clean = (slug or re.sub(r"[^a-z0-9]+", "-", name_lower).strip("-"))
        slug_clean = slug_clean.lower()
        verification_status = "PENDING"

        org_item: dict[str, Any] = {
            "PK": f"ORG#{org_id}",
            "SK": "METADATA",
            "GSI1PK": "ORG",
            "GSI1SK": f"{name_lower}#{org_id}",
            "GSI2PK": f"STATUS#{verification_status}",
            "GSI2SK": f"{city_lower}#{org_id}",
            "organization_id": org_id,
            "name": name_clean,
            "organization_name": name_clean,
            "organization_name_lower": name_lower,
            "slug": slug_clean,
            "description": description,
            "logo_url": logo_url,
            "organization_type": organization_type,
            "email": email.strip().lower() if email else None,
            "city": city_clean or None,
            "state": state.strip() if state else None,
            "verification_status": verification_status,
            "created_by_user_id": creator_user_id,
            "created_by": creator_user_id,
            "created_at": now,
            "updated_at": now,
        }
        slug_lock: dict[str, Any] = {
            "PK": f"SLUG#{slug_clean}",
            "SK": "LOCK",
            "organization_id": org_id,
            "created_at": now,
        }

        membership_item: dict[str, Any] = {
            "PK": f"ORG#{org_id}",
            "SK": f"MEMBER#{creator_user_id}",
            "GSI1PK": f"USER#{creator_user_id}",
            "GSI1SK": f"ORG#{org_id}",
            "organization_id": org_id,
            "user_id": creator_user_id,
            "membership_role": "ORGANIZATION_ADMIN",
            "membership_status": "ACTIVE",
            "joined_at": now,
            "updated_at": now,
        }

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self.orgs_table_name,
                            "Item": serialize_item(org_item),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.memberships_table_name,
                            "Item": serialize_item(membership_item),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.orgs_table_name,
                            "Item": serialize_item(slug_lock),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                ]
            )
            return org_item, membership_item
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("Organization or initial membership already exists.") from exc
            logger.error(
                "DynamoDB create_organization_with_admin failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to create organization.") from exc

    def update_organization(
        self,
        *,
        organization_id: str,
        current_org: dict[str, Any],
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        """Update mutable organization metadata while keeping GSI keys consistent."""
        if not updates:
            return current_org

        now = _utc_now_iso()
        payload: dict[str, Any] = {**updates, "updated_at": now}

        if "organization_name" in updates and updates["organization_name"] is not None:
            name_clean = str(updates["organization_name"]).strip()
            name_lower = name_clean.lower()
            payload["organization_name"] = name_clean
            payload["organization_name_lower"] = name_lower
            payload["GSI1SK"] = f"{name_lower}#{organization_id}"

        if "city" in updates and updates["city"] is not None:
            city_clean = str(updates["city"]).strip()
            city_lower = city_clean.lower()
            payload["city"] = city_clean
            payload["GSI2SK"] = f"{city_lower}#{organization_id}"

        if "email" in updates and updates["email"] is not None:
            payload["email"] = str(updates["email"]).strip().lower()

        set_clauses: list[str] = []
        remove_clauses: list[str] = []
        expr_names: dict[str, str] = {}
        expr_values: dict[str, Any] = {}

        for idx, (field, value) in enumerate(payload.items()):
            name_key = f"#f{idx}"
            expr_names[name_key] = field
            if value is None:
                remove_clauses.append(name_key)
            else:
                val_key = f":v{idx}"
                expr_values[val_key] = value
                set_clauses.append(f"{name_key} = {val_key}")

        parts: list[str] = []
        if set_clauses:
            parts.append("SET " + ", ".join(set_clauses))
        if remove_clauses:
            parts.append("REMOVE " + ", ".join(remove_clauses))

        kwargs: dict[str, Any] = {
            "Key": {"PK": f"ORG#{organization_id}", "SK": "METADATA"},
            "UpdateExpression": " ".join(parts),
            "ConditionExpression": "attribute_exists(PK)",
            "ExpressionAttributeNames": expr_names,
            "ReturnValues": "ALL_NEW",
        }
        if expr_values:
            kwargs["ExpressionAttributeValues"] = expr_values

        try:
            resp = self.orgs_table.update_item(**kwargs)
            return resp["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise NotFoundError("Organization not found.") from exc
            logger.error(
                "DynamoDB update_organization failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to update organization.") from exc

    def find_organizations(
        self,
        *,
        name_prefix: str | None = None,
        verification_status: str | None = None,
        city: str | None = None,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        """Query organizations via GSI1 (name prefix) or GSI2 (status + city) without scans."""
        try:
            if verification_status:
                key_expr = Key("GSI2PK").eq(f"STATUS#{verification_status.upper()}")
                if city:
                    key_expr = key_expr & Key("GSI2SK").begins_with(
                        f"{city.strip().lower()}#"
                    )
                resp = self.orgs_table.query(
                    IndexName="GSI2",
                    KeyConditionExpression=key_expr,
                    Limit=limit,
                )
                return resp.get("Items", [])

            key_expr = Key("GSI1PK").eq("ORG")
            if name_prefix:
                key_expr = key_expr & Key("GSI1SK").begins_with(
                    name_prefix.strip().lower()
                )
            query_limit = max(limit, 100) if city else limit
            resp = self.orgs_table.query(
                IndexName="GSI1",
                KeyConditionExpression=key_expr,
                Limit=query_limit,
            )
            items = resp.get("Items", [])
            if city:
                city_lower = city.strip().lower()
                items = [
                    item
                    for item in items
                    if str(item.get("city") or "").strip().lower() == city_lower
                ]
            return items[:limit]
        except ClientError as exc:
            logger.error(
                "DynamoDB find_organizations failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to query organizations.") from exc

    # ------------------------------------------------------------------
    # OrganizationMemberships table operations
    # ------------------------------------------------------------------

    def get_membership(
        self, *, organization_id: str, user_id: str
    ) -> dict[str, Any] | None:
        """Fetch a user's membership in a specific organization (GetItem)."""
        try:
            resp = self.memberships_table.get_item(
                Key={
                    "PK": f"ORG#{organization_id}",
                    "SK": f"MEMBER#{user_id}",
                }
            )
            return resp.get("Item")
        except ClientError as exc:
            logger.error(
                "DynamoDB get_membership failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to check organization membership.") from exc

    def create_membership(
        self,
        *,
        organization_id: str,
        user_id: str,
        membership_role: str,
        membership_status: str = "ACTIVE",
    ) -> dict[str, Any]:
        """Create an organization membership using conditional write to prevent duplicates."""
        now = _utc_now_iso()
        item: dict[str, Any] = {
            "PK": f"ORG#{organization_id}",
            "SK": f"MEMBER#{user_id}",
            "GSI1PK": f"USER#{user_id}",
            "GSI1SK": f"ORG#{organization_id}",
            "organization_id": organization_id,
            "user_id": user_id,
            "membership_role": membership_role,
            "membership_status": membership_status,
            "joined_at": now,
            "updated_at": now,
        }

        try:
            # Verify organization still exists and prevent duplicate membership atomically
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "ConditionCheck": {
                            "TableName": self.orgs_table_name,
                            "Key": serialize_item(
                                {"PK": f"ORG#{organization_id}", "SK": "METADATA"}
                            ),
                            "ConditionExpression": "attribute_exists(PK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.memberships_table_name,
                            "Item": serialize_item(item),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                ]
            )
            return item
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TransactionCanceledException":
                reasons = extract_transaction_cancellation_reasons(exc)
                if len(reasons) >= 1 and reasons[0] == "ConditionalCheckFailed":
                    raise NotFoundError("Organization not found.") from exc
                if len(reasons) >= 2 and reasons[1] == "ConditionalCheckFailed":
                    raise ConflictError(
                        "User is already a member of this organization."
                    ) from exc
                raise ConflictError("Membership creation conflicted with existing state.") from exc
            logger.error(
                "DynamoDB create_membership failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to create organization membership.") from exc

    def create_pending_membership(
        self, *, organization_id: str, email: str, membership_role: str
    ) -> dict[str, Any]:
        """Create an invitation for an email without requiring a Cognito account."""
        now = _utc_now_iso()
        item = {
            "PK": f"ORG#{organization_id}",
            "SK": f"INVITE#{email}",
            "GSI1PK": f"EMAIL#{email}",
            "GSI1SK": f"ORG#{organization_id}",
            "organization_id": organization_id,
            "email": email,
            "membership_role": membership_role,
            "membership_status": "PENDING",
            "created_at": now,
            "updated_at": now,
        }
        try:
            self.memberships_table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(PK)",
            )
            return item
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("An invitation already exists for this email.") from exc
            raise ExternalServiceError("Failed to create invitation.") from exc

    def update_membership_role(
        self, *, organization_id: str, user_id: str, membership_role: str
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        try:
            resp = self.memberships_table.update_item(
                Key={"PK": f"ORG#{organization_id}", "SK": f"MEMBER#{user_id}"},
                UpdateExpression="SET membership_role = :role, updated_at = :now",
                ConditionExpression="attribute_exists(PK)",
                ExpressionAttributeValues={":role": membership_role, ":now": now},
                ReturnValues="ALL_NEW",
            )
            return resp["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise NotFoundError("Organization membership not found.") from exc
            raise ExternalServiceError("Failed to update organization membership.") from exc

    def delete_membership(self, *, organization_id: str, user_id: str) -> None:
        try:
            self.memberships_table.delete_item(
                Key={"PK": f"ORG#{organization_id}", "SK": f"MEMBER#{user_id}"},
                ConditionExpression="attribute_exists(PK)",
            )
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise NotFoundError("Organization membership not found.") from exc
            raise ExternalServiceError("Failed to remove organization membership.") from exc

    def count_active_admins(self, organization_id: str) -> int:
        members = self.list_organization_members(organization_id, limit=100)
        return sum(
            1
            for member in members
            if member.get("membership_status") == "ACTIVE"
            and member.get("membership_role") == "ORGANIZATION_ADMIN"
        )

    def list_organization_members(
        self, organization_id: str, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        """List all memberships for an organization via primary key Query (no scan)."""
        try:
            resp = self.memberships_table.query(
                KeyConditionExpression=(
                    Key("PK").eq(f"ORG#{organization_id}")
                    & Key("SK").begins_with("MEMBER#")
                ),
                Limit=limit,
            )
            return resp.get("Items", [])
        except ClientError as exc:
            logger.error(
                "DynamoDB list_organization_members failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to list organization members.") from exc

    def list_organizations_for_user(
        self, user_id: str, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        """List all organization memberships for a user via GSI1 Query (no scan)."""
        try:
            resp = self.memberships_table.query(
                IndexName="GSI1",
                KeyConditionExpression=(
                    Key("GSI1PK").eq(f"USER#{user_id}")
                    & Key("GSI1SK").begins_with("ORG#")
                ),
                Limit=limit,
            )
            return resp.get("Items", [])
        except ClientError as exc:
            logger.error(
                "DynamoDB list_organizations_for_user failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to list user organizations.") from exc

