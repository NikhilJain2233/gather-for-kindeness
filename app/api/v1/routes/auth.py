"""Cognito-backed authentication endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.core.exceptions import AuthenticationError
from app.core.logging import request_id_ctx
from app.core.rbac import AuthenticatedUser, require_authenticated_user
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
from app.schemas.common import APIResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def get_auth_service() -> AuthService:
    return AuthService()


@router.post(
    "/register",
    response_model=APIResponse[RegisterResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user in Amazon Cognito",
)
async def register(
    payload: RegisterRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[RegisterResponse]:
    result = service.register(payload)
    return APIResponse(
        success=True,
        data=result,
        message="Registration initiated. Please verify your email.",
        request_id=request_id_ctx.get(),
    )


@router.post(
    "/verify-email",
    response_model=APIResponse[MessageData],
    summary="Confirm email verification code",
)
async def verify_email(
    payload: VerifyEmailRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[MessageData]:
    result = service.verify_email(payload)
    return APIResponse(success=True, data=result, request_id=request_id_ctx.get())


@router.post(
    "/resend-verification",
    response_model=APIResponse[MessageData],
    summary="Resend email verification code",
)
async def resend_verification(
    payload: ResendVerificationRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[MessageData]:
    result = service.resend_verification(payload)
    return APIResponse(success=True, data=result, request_id=request_id_ctx.get())


@router.post(
    "/login",
    response_model=APIResponse[TokenResponse],
    summary="Authenticate user via Cognito and obtain tokens",
)
async def login(
    payload: LoginRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[TokenResponse]:
    result = service.login(payload)
    return APIResponse(success=True, data=result, request_id=request_id_ctx.get())


@router.post(
    "/refresh",
    response_model=APIResponse[TokenResponse],
    summary="Refresh access and ID tokens using a Cognito refresh token",
)
async def refresh_token(
    payload: RefreshTokenRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[TokenResponse]:
    result = service.refresh_tokens(payload)
    return APIResponse(success=True, data=result, request_id=request_id_ctx.get())


@router.post(
    "/forgot-password",
    response_model=APIResponse[MessageData],
    summary="Initiate Cognito password reset flow",
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[MessageData]:
    result = service.forgot_password(payload)
    return APIResponse(success=True, data=result, request_id=request_id_ctx.get())


@router.post(
    "/reset-password",
    response_model=APIResponse[MessageData],
    summary="Confirm password reset with verification code",
)
async def reset_password(
    payload: ResetPasswordRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[MessageData]:
    result = service.reset_password(payload)
    return APIResponse(success=True, data=result, request_id=request_id_ctx.get())


@router.post(
    "/logout",
    response_model=APIResponse[MessageData],
    summary="Sign out user globally from Cognito",
)
async def logout(
    request: Request,
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[MessageData]:
    if current_user.token_use != "access":
        raise AuthenticationError("An access token is required to sign out.")
    auth_header = request.headers.get("Authorization", "")
    access_token = auth_header.split(" ", 1)[1].strip()
    result = service.logout(access_token)
    return APIResponse(success=True, data=result, request_id=request_id_ctx.get())


@router.post(
    "/revoke",
    response_model=APIResponse[MessageData],
    summary="Revoke a Cognito refresh token",
)
async def revoke_token(
    payload: RevokeTokenRequest,
    current_user: Annotated[AuthenticatedUser, Depends(require_authenticated_user)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> APIResponse[MessageData]:
    _ = current_user
    result = service.revoke_token(payload)
    return APIResponse(success=True, data=result, request_id=request_id_ctx.get())

