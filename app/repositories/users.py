"""DynamoDB repository for Users and UserProfiles tables."""

from __future__ import annotations

import uuid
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
    normalize_dynamodb_value,
    serialize_item,
    serialize_value,
)

logger = get_logger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class UsersRepository:
    """Data access layer for `Users` and `UserProfiles` DynamoDB tables."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client, self.resource = get_dynamodb_clients(self.settings)
        self.users_table = self.resource.Table(self.settings.dynamodb_users_table)
        self.profiles_table = self.resource.Table(
            self.settings.dynamodb_user_profiles_table
        )

    @property
    def users_table_name(self) -> str:
        return self.settings.dynamodb_users_table

    @property
    def profiles_table_name(self) -> str:
        return self.settings.dynamodb_user_profiles_table

    # ------------------------------------------------------------------
    # Users table operations
    # ------------------------------------------------------------------

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        """Fetch user metadata record by internal user_id (GetItem)."""
        try:
            resp = self.users_table.get_item(
                Key={"PK": f"USER#{user_id}", "SK": "METADATA"}
            )
            return resp.get("Item")
        except ClientError as exc:
            logger.error(
                "DynamoDB get_user_by_id failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to query user record.") from exc

    def get_user_by_cognito_sub(self, cognito_sub: str) -> dict[str, Any] | None:
        """Find user metadata by Cognito subject via Users.GSI1 (no table scan)."""
        try:
            resp = self.users_table.query(
                IndexName="GSI1",
                KeyConditionExpression=(
                    Key("GSI1PK").eq(f"COGNITO_SUB#{cognito_sub}")
                    & Key("GSI1SK").eq("METADATA")
                ),
                Limit=1,
            )
            items = resp.get("Items", [])
            return items[0] if items else None
        except ClientError as exc:
            logger.error(
                "DynamoDB get_user_by_cognito_sub failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to query user by identity.") from exc

    def create_user(
        self,
        *,
        cognito_sub: str,
        email: str,
        email_verified: bool = False,
        account_status: str = "ACTIVE",
        platform_roles: list[str] | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        """Atomically create a User record and Cognito-sub uniqueness lock."""
        uid = user_id or str(uuid.uuid4())
        now = _utc_now_iso()
        roles = platform_roles or ["VOLUNTEER"]
        normalized_email = email.strip().lower()

        user_item: dict[str, Any] = {
            "PK": f"USER#{uid}",
            "SK": "METADATA",
            "GSI1PK": f"COGNITO_SUB#{cognito_sub}",
            "GSI1SK": "METADATA",
            "user_id": uid,
            "cognito_sub": cognito_sub,
            "email": normalized_email,
            "email_verified": email_verified,
            "account_status": account_status,
            "platform_roles": roles,
            "created_at": now,
            "updated_at": now,
        }
        lock_item: dict[str, Any] = {
            "PK": f"COGNITO_SUB#{cognito_sub}",
            "SK": "LOCK",
            "user_id": uid,
            "created_at": now,
        }

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self.users_table_name,
                            "Item": serialize_item(user_item),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.users_table_name,
                            "Item": serialize_item(lock_item),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                ]
            )
            return user_item
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise ConflictError("User already exists for this Cognito identity.") from exc
            logger.error(
                "DynamoDB create_user transaction failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to create user record.") from exc

    def ensure_user_for_cognito_sub(
        self,
        *,
        cognito_sub: str,
        email: str | None,
        email_verified: bool | None,
        default_roles: list[str] | None = None,
    ) -> dict[str, Any]:
        """Return existing user for cognito_sub or provision one atomically."""
        existing = self.get_user_by_cognito_sub(cognito_sub)
        if existing is not None:
            # Sync email or verification upgrade if newly verified via Cognito token
            updates: dict[str, Any] = {}
            if email and not existing.get("email"):
                updates["email"] = email.strip().lower()
            if email_verified is True and not existing.get("email_verified"):
                updates["email_verified"] = True
            if updates:
                return self.update_user_metadata(existing["user_id"], updates)
            return existing

        try:
            return self.create_user(
                cognito_sub=cognito_sub,
                email=email or "",
                email_verified=bool(email_verified),
                account_status="ACTIVE",
                platform_roles=default_roles or ["VOLUNTEER"],
            )
        except ConflictError:
            # Concurrent provisioning race: fetch the winning record
            winner = self.get_user_by_cognito_sub(cognito_sub)
            if winner is not None:
                return winner
            raise

    def update_user_metadata(
        self, user_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        """Update non-key attributes on Users metadata record."""
        if not updates:
            existing = self.get_user_by_id(user_id)
            if existing is None:
                raise NotFoundError("User not found.")
            return existing

        payload = {**updates, "updated_at": _utc_now_iso()}
        expr_parts: list[str] = []
        expr_names: dict[str, str] = {}
        expr_values: dict[str, Any] = {}
        for idx, (field, val) in enumerate(payload.items()):
            name_key = f"#f{idx}"
            val_key = f":v{idx}"
            expr_names[name_key] = field
            expr_values[val_key] = val
            expr_parts.append(f"{name_key} = {val_key}")

        try:
            resp = self.users_table.update_item(
                Key={"PK": f"USER#{user_id}", "SK": "METADATA"},
                UpdateExpression="SET " + ", ".join(expr_parts),
                ConditionExpression="attribute_exists(PK)",
                ExpressionAttributeNames=expr_names,
                ExpressionAttributeValues=expr_values,
                ReturnValues="ALL_NEW",
            )
            return resp["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise NotFoundError("User not found.") from exc
            raise ExternalServiceError("Failed to update user metadata.") from exc

    def mark_email_verified(self, cognito_sub: str) -> dict[str, Any] | None:
        """Mark a user's email as verified if their Users record exists."""
        existing = self.get_user_by_cognito_sub(cognito_sub)
        if existing is None:
            return None
        if existing.get("email_verified") is True:
            return existing
        return self.update_user_metadata(existing["user_id"], {"email_verified": True})

    # ------------------------------------------------------------------
    # UserProfiles table operations
    # ------------------------------------------------------------------

    def get_profile_by_user_id(self, user_id: str) -> dict[str, Any] | None:
        """Fetch user profile by internal user_id (GetItem)."""
        try:
            resp = self.profiles_table.get_item(
                Key={"PK": f"USER#{user_id}", "SK": "PROFILE"}
            )
            return resp.get("Item")
        except ClientError as exc:
            logger.error(
                "DynamoDB get_profile_by_user_id failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to fetch user profile.") from exc

    def get_profile_by_username(self, username: str) -> dict[str, Any] | None:
        """Find user profile by username via UserProfiles.GSI1 (no table scan)."""
        normalized = username.strip().lower()
        try:
            resp = self.profiles_table.query(
                IndexName="GSI1",
                KeyConditionExpression=(
                    Key("GSI1PK").eq(f"USERNAME#{normalized}")
                    & Key("GSI1SK").eq("PROFILE")
                ),
                Limit=1,
            )
            items = resp.get("Items", [])
            return items[0] if items else None
        except ClientError as exc:
            logger.error(
                "DynamoDB get_profile_by_username failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to query profile by username.") from exc

    def create_profile(
        self,
        *,
        user_id: str,
        full_name: str,
        username: str,
        bio: str | None = None,
        city: str | None = None,
        state: str | None = None,
        country: str | None = None,
        avatar_url: str | None = None,
        interests: list[str] | None = None,
        contribution_role: str | None = None,
        avatar_key: str | None = None,
    ) -> dict[str, Any]:
        """Atomically create UserProfile and reserve unique username lock."""
        now = _utc_now_iso()
        username_clean = username.strip()
        username_lower = username_clean.lower()

        profile_item: dict[str, Any] = {
            "PK": f"USER#{user_id}",
            "SK": "PROFILE",
            "GSI1PK": f"USERNAME#{username_lower}",
            "GSI1SK": "PROFILE",
            "user_id": user_id,
            "full_name": full_name.strip(),
            "username": username_clean,
            "username_lower": username_lower,
            "bio": bio,
            "city": city,
            "state": state,
            "country": country,
            "avatar_url": avatar_url,
            "interests": interests or [],
            "contribution_role": contribution_role,
            "avatar_key": avatar_key,
            "created_at": now,
            "updated_at": now,
        }
        username_lock: dict[str, Any] = {
            "PK": f"USERNAME#{username_lower}",
            "SK": "LOCK",
            "user_id": user_id,
            "created_at": now,
        }

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self.profiles_table_name,
                            "Item": serialize_item(profile_item),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.profiles_table_name,
                            "Item": serialize_item(username_lock),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                ]
            )
            return profile_item
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TransactionCanceledException":
                reasons = extract_transaction_cancellation_reasons(exc)
                if len(reasons) >= 1 and reasons[0] == "ConditionalCheckFailed":
                    raise ConflictError(
                        "A profile already exists for this user."
                    ) from exc
                if len(reasons) >= 2 and reasons[1] == "ConditionalCheckFailed":
                    raise ConflictError("Username is already taken.") from exc
                raise ConflictError("Profile creation conflicted with existing data.") from exc
            logger.error(
                "DynamoDB create_profile failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to create user profile.") from exc

    def update_profile(
        self,
        *,
        user_id: str,
        current_profile: dict[str, Any],
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        """Update user profile, rotating unique username lock atomically if changed."""
        if not updates:
            return current_profile

        now = _utc_now_iso()
        new_username = updates.get("username")
        old_username_lower = str(current_profile["username_lower"])

        if new_username is not None and new_username.strip().lower() != old_username_lower:
            new_clean = new_username.strip()
            new_lower = new_clean.lower()
            payload = {
                **updates,
                "username": new_clean,
                "username_lower": new_lower,
                "GSI1PK": f"USERNAME#{new_lower}",
                "updated_at": now,
            }
            return self._update_profile_with_username_swap(
                user_id=user_id,
                old_username_lower=old_username_lower,
                new_username_lower=new_lower,
                payload=payload,
                now=now,
            )

        # Non-username update (or casing-only update on same lowercase username)
        payload = {**updates, "updated_at": now}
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

        update_expr_parts: list[str] = []
        if set_clauses:
            update_expr_parts.append("SET " + ", ".join(set_clauses))
        if remove_clauses:
            update_expr_parts.append("REMOVE " + ", ".join(remove_clauses))

        update_kwargs: dict[str, Any] = {
            "Key": {"PK": f"USER#{user_id}", "SK": "PROFILE"},
            "UpdateExpression": " ".join(update_expr_parts),
            "ConditionExpression": "attribute_exists(PK)",
            "ExpressionAttributeNames": expr_names,
            "ReturnValues": "ALL_NEW",
        }
        if expr_values:
            update_kwargs["ExpressionAttributeValues"] = normalize_dynamodb_value(expr_values)

        try:
            resp = self.profiles_table.update_item(**update_kwargs)
            return resp["Attributes"]
        except ClientError as exc:
            if is_conditional_check_failed(exc):
                raise NotFoundError("User profile not found.") from exc
            logger.error(
                "DynamoDB update_profile failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to update user profile.") from exc

    def _update_profile_with_username_swap(
        self,
        *,
        user_id: str,
        old_username_lower: str,
        new_username_lower: str,
        payload: dict[str, Any],
        now: str,
    ) -> dict[str, Any]:
        set_clauses: list[str] = []
        remove_clauses: list[str] = []
        expr_names: dict[str, str] = {"#un_lower": "username_lower"}
        expr_values: dict[str, dict[str, Any]] = {
            ":old_un": serialize_value(old_username_lower)
        }

        for idx, (field, value) in enumerate(payload.items()):
            name_key = f"#f{idx}"
            expr_names[name_key] = field
            if value is None:
                remove_clauses.append(name_key)
            else:
                val_key = f":v{idx}"
                expr_values[val_key] = serialize_value(value)
                set_clauses.append(f"{name_key} = {val_key}")

        update_parts: list[str] = []
        if set_clauses:
            update_parts.append("SET " + ", ".join(set_clauses))
        if remove_clauses:
            update_parts.append("REMOVE " + ", ".join(remove_clauses))

        new_lock = {
            "PK": f"USERNAME#{new_username_lower}",
            "SK": "LOCK",
            "user_id": user_id,
            "created_at": now,
        }

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Delete": {
                            "TableName": self.profiles_table_name,
                            "Key": serialize_item(
                                {
                                    "PK": f"USERNAME#{old_username_lower}",
                                    "SK": "LOCK",
                                }
                            ),
                            "ConditionExpression": "user_id = :uid",
                            "ExpressionAttributeValues": {
                                ":uid": serialize_value(user_id)
                            },
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.profiles_table_name,
                            "Item": serialize_item(new_lock),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.profiles_table_name,
                            "Key": serialize_item(
                                {"PK": f"USER#{user_id}", "SK": "PROFILE"}
                            ),
                            "UpdateExpression": " ".join(update_parts),
                            "ConditionExpression": (
                                "attribute_exists(PK) AND #un_lower = :old_un"
                            ),
                            "ExpressionAttributeNames": expr_names,
                            "ExpressionAttributeValues": expr_values,
                        }
                    },
                ]
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TransactionCanceledException":
                reasons = extract_transaction_cancellation_reasons(exc)
                if len(reasons) >= 2 and reasons[1] == "ConditionalCheckFailed":
                    raise ConflictError("Username is already taken.") from exc
                raise ConflictError(
                    "Profile update conflicted with concurrent modification."
                ) from exc
            logger.error(
                "DynamoDB update_profile username swap failed",
                extra={"extra_fields": {"error_code": exc.response["Error"]["Code"]}},
            )
            raise ExternalServiceError("Failed to update user profile.") from exc

        updated = self.get_profile_by_user_id(user_id)
        if updated is None:
            raise NotFoundError("User profile not found.")
        return updated

