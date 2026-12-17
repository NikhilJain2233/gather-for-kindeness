"""Cognito-backed authentication service (no local password store)."""

from __future__ import annotations

import base64
import hashlib
import hmac
from typing import Any

import boto3
import jwt
from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AuthenticationError,
    BadRequestError,
    ConflictError,
    ExternalServiceError,
    ForbiddenError,
    ValidationAppError,
)
from app.core.logging import get_logger
from app.repositories.users import UsersRepository
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageData,
    RefreshTokenRequest,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    RevokeTokenRequest,
    TokenResponse,
    VerifyEmailRequest,
)

logger = get_logger(__name__)


class AuthService:
    """Delegates all credential and session operations to Amazon Cognito User Pools."""

    def __init__(
        self,
        settings: Settings | None = None,
        cognito_client: Any | None = None,
        users_repo: UsersRepository | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._cognito = cognito_client or boto3.client(
            "cognito-idp",
            region_name=self.settings.aws_region,
            config=Config(
                region_name=self.settings.aws_region,
                # Cognito User Pool client operations (SignUp, InitiateAuth, etc.) use
                # client/token authentication rather than SigV4 IAM credentials, keeping
                # Cognito identity flows completely decoupled from the Lambda IAM role.
                signature_version=UNSIGNED,
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=10,
            ),
        )
        self.users_repo = users_repo or UsersRepository(self.settings)

    def _ensure_configured(self) -> None:
        if not self.settings.cognito_client_id:
            raise ExternalServiceError("Cognito client is not configured.")

    def _compute_secret_hash(self, username: str) -> str | None:
        if not self.settings.cognito_client_secret:
            return None
        msg = f"{username}{self.settings.cognito_client_id}".encode()
        key = self.settings.cognito_client_secret.encode()
        digest = hmac.new(key, msg, hashlib.sha256).digest()
        return base64.b64encode(digest).decode()

    @staticmethod
    def _map_cognito_error(exc: ClientError, *, context: str) -> Exception:
        code = exc.response.get("Error", {}).get("Code", "")
        logger.warning(
            "Cognito operation failed",
            extra={"extra_fields": {"context": context, "cognito_error_code": code}},
        )
        if code == "UsernameExistsException":
            return ConflictError("An account with this email already exists.")
        if code == "InvalidPasswordException":
            return ValidationAppError(
                "Password does not satisfy Cognito password policy requirements."
            )
        if code in {"CodeMismatchException", "ExpiredCodeException"}:
            return BadRequestError("Verification or reset code is invalid or expired.")
        if code == "UserNotConfirmedException":
            return ForbiddenError("Email verification is required before signing in.")
        if code in {"NotAuthorizedException", "UserNotFoundException"}:
            return AuthenticationError("Invalid authentication credentials or token.")
        if code in {
            "InvalidParameterException",
            "TooManyRequestsException",
            "LimitExceededException",
        }:
            return BadRequestError("Authentication request could not be completed.")
        return ExternalServiceError("Authentication provider request failed.")

    def register(self, payload: RegisterRequest) -> RegisterResponse:
        """Register a user in Amazon Cognito and provision initial DynamoDB user metadata."""
        self._ensure_configured()
        email = str(payload.email).strip().lower()
        params: dict[str, Any] = {
            "ClientId": self.settings.cognito_client_id,
            "Username": email,
            "Password": payload.password,
            "UserAttributes": [{"Name": "email", "Value": email}],
        }
        secret_hash = self._compute_secret_hash(email)
        if secret_hash:
            params["SecretHash"] = secret_hash

        try:
            resp = self._cognito.sign_up(**params)
        except ClientError as exc:
            raise self._map_cognito_error(exc, context="register") from exc

        cognito_sub = resp["UserSub"]
        user_confirmed = bool(resp.get("UserConfirmed", False))
        user_record = self.users_repo.ensure_user_for_cognito_sub(
            cognito_sub=cognito_sub,
            email=email,
            email_verified=user_confirmed,
            default_roles=["VOLUNTEER"],
        )

        delivery = resp.get("CodeDeliveryDetails") or {}
        return RegisterResponse(
            user_id=str(user_record["user_id"]),
            user_confirmed=user_confirmed,
            code_delivery_destination=delivery.get("Destination"),
        )

    def verify_email(self, payload: VerifyEmailRequest) -> MessageData:
        """Confirm Cognito user email verification code."""
        self._ensure_configured()
        email = str(payload.email).strip().lower()
        params: dict[str, Any] = {
            "ClientId": self.settings.cognito_client_id,
            "Username": email,
            "ConfirmationCode": payload.confirmation_code.strip(),
        }
        secret_hash = self._compute_secret_hash(email)
        if secret_hash:
            params["SecretHash"] = secret_hash

        try:
            self._cognito.confirm_sign_up(**params)
        except ClientError as exc:
            raise self._map_cognito_error(exc, context="verify_email") from exc

        return MessageData(message="Email verified successfully.")

    def resend_verification(self, payload: ResendVerificationRequest) -> MessageData:
        """Resend email confirmation code via Cognito."""
        self._ensure_configured()
        email = str(payload.email).strip().lower()
        params: dict[str, Any] = {
            "ClientId": self.settings.cognito_client_id,
            "Username": email,
        }
        secret_hash = self._compute_secret_hash(email)
        if secret_hash:
            params["SecretHash"] = secret_hash

        try:
            self._cognito.resend_confirmation_code(**params)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code == "UserNotFoundException":
                # Do not enumerate accounts
                return MessageData(
                    message="If an unverified account exists, a confirmation code has been sent."
                )
            raise self._map_cognito_error(exc, context="resend_verification") from exc

        return MessageData(
            message="If an unverified account exists, a confirmation code has been sent."
        )

    def login(self, payload: LoginRequest) -> TokenResponse:
        """Authenticate via Cognito USER_PASSWORD_AUTH and return Cognito tokens."""
        self._ensure_configured()
        email = str(payload.email).strip().lower()
        auth_params: dict[str, str] = {
            "USERNAME": email,
            "PASSWORD": payload.password,
        }
        secret_hash = self._compute_secret_hash(email)
        if secret_hash:
            auth_params["SECRET_HASH"] = secret_hash

        try:
            resp = self._cognito.initiate_auth(
                ClientId=self.settings.cognito_client_id,
                AuthFlow="USER_PASSWORD_AUTH",
                AuthParameters=auth_params,
            )
        except ClientError as exc:
            raise self._map_cognito_error(exc, context="login") from exc

        result = resp.get("AuthenticationResult")
        if not result or "AccessToken" not in result:
            raise AuthenticationError("Additional authentication challenge required.")

        # Cognito only issues tokens via InitiateAuth after account confirmation.
        # Sync email_verified in DynamoDB using the sub from Cognito's direct TLS response.
        try:
            raw_claims = jwt.decode(
                result["AccessToken"], options={"verify_signature": False}
            )
            sub = raw_claims.get("sub")
            if isinstance(sub, str) and sub:
                self.users_repo.mark_email_verified(sub)
        except Exception as exc:
            logger.debug(
                "Non-fatal email_verified sync skipped after login",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )

        return TokenResponse(
            access_token=result["AccessToken"],
            id_token=result.get("IdToken"),
            refresh_token=result.get("RefreshToken"),
            token_type=result.get("TokenType", "Bearer"),
            expires_in=int(result.get("ExpiresIn", 3600)),
        )

    def refresh_tokens(self, payload: RefreshTokenRequest) -> TokenResponse:
        """Exchange a Cognito refresh token for fresh access and ID tokens."""
        self._ensure_configured()
        auth_params: dict[str, str] = {"REFRESH_TOKEN": payload.refresh_token}
        if self.settings.cognito_client_secret and payload.username:
            secret_hash = self._compute_secret_hash(payload.username)
            if secret_hash:
                auth_params["SECRET_HASH"] = secret_hash

        try:
            resp = self._cognito.initiate_auth(
                ClientId=self.settings.cognito_client_id,
                AuthFlow="REFRESH_TOKEN_AUTH",
                AuthParameters=auth_params,
            )
        except ClientError as exc:
            raise self._map_cognito_error(exc, context="refresh_tokens") from exc

        result = resp.get("AuthenticationResult")
        if not result or "AccessToken" not in result:
            raise AuthenticationError("Unable to refresh authentication tokens.")

        return TokenResponse(
            access_token=result["AccessToken"],
            id_token=result.get("IdToken"),
            refresh_token=result.get("RefreshToken"),
            token_type=result.get("TokenType", "Bearer"),
            expires_in=int(result.get("ExpiresIn", 3600)),
        )

    def forgot_password(self, payload: ForgotPasswordRequest) -> MessageData:
        """Trigger Cognito forgot-password flow without leaking account existence."""
        self._ensure_configured()
        email = str(payload.email).strip().lower()
        params: dict[str, Any] = {
            "ClientId": self.settings.cognito_client_id,
            "Username": email,
        }
        secret_hash = self._compute_secret_hash(email)
        if secret_hash:
            params["SecretHash"] = secret_hash

        try:
            self._cognito.forgot_password(**params)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code == "UserNotFoundException":
                return MessageData(
                    message="If an account exists for that email, a reset code has been sent."
                )
            raise self._map_cognito_error(exc, context="forgot_password") from exc

        return MessageData(
            message="If an account exists for that email, a reset code has been sent."
        )

    def reset_password(self, payload: ResetPasswordRequest) -> MessageData:
        """Complete Cognito password reset using confirmation code."""
        self._ensure_configured()
        email = str(payload.email).strip().lower()
        params: dict[str, Any] = {
            "ClientId": self.settings.cognito_client_id,
            "Username": email,
            "ConfirmationCode": payload.confirmation_code.strip(),
            "Password": payload.new_password,
        }
        secret_hash = self._compute_secret_hash(email)
        if secret_hash:
            params["SecretHash"] = secret_hash

        try:
            self._cognito.confirm_forgot_password(**params)
        except ClientError as exc:
            raise self._map_cognito_error(exc, context="reset_password") from exc

        return MessageData(message="Password has been reset successfully.")

    def logout(self, access_token: str) -> MessageData:
        """Sign out user globally across Cognito sessions using their access token."""
        self._ensure_configured()
        try:
            self._cognito.global_sign_out(AccessToken=access_token)
        except ClientError as exc:
            raise self._map_cognito_error(exc, context="logout") from exc
        return MessageData(message="Signed out successfully.")

    def revoke_token(self, payload: RevokeTokenRequest) -> MessageData:
        """Revoke a Cognito refresh token (and all access tokens issued from it)."""
        self._ensure_configured()
        params: dict[str, Any] = {
            "Token": payload.refresh_token,
            "ClientId": self.settings.cognito_client_id,
        }
        if self.settings.cognito_client_secret:
            params["ClientSecret"] = self.settings.cognito_client_secret

        try:
            self._cognito.revoke_token(**params)
        except ClientError as exc:
            raise self._map_cognito_error(exc, context="revoke_token") from exc
        return MessageData(message="Token revoked successfully.")
