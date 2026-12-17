"""Authentication REST API endpoints (Phase 18 Auth Slice)."""

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import get_auth_service, get_current_user_context, get_current_user_profile
from app.auth import AuthService
from app.database import UserPublicRecord
from app.retrieval import RetrievalAuthContext
from app.security import auth_rate_limit, limiter
from app.schemas import (
    AuthTokenResponse,
    ChangePasswordRequest,
    ErrorResponse,
    PasswordChangeResponse,
    UserLoginRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
    UserRegisterRequest,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _to_profile(user: UserPublicRecord) -> UserProfileResponse:
    return UserProfileResponse(
        user_id=user.user_id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Register a new user account and issue a bearer JWT access token",
)
@limiter.limit(auth_rate_limit)
def register_user(
    request: Request,
    payload: UserRegisterRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthTokenResponse:
    user, token, expires_in = auth_service.register(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
    )
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=_to_profile(user),
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Authenticate email and password to receive a bearer JWT access token",
)
@limiter.limit(auth_rate_limit)
def login_user(
    request: Request,
    payload: UserLoginRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthTokenResponse:
    user, token, expires_in = auth_service.login(
        email=payload.email,
        password=payload.password,
    )
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=_to_profile(user),
    )


@router.get(
    "/me",
    response_model=UserProfileResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Return the currently authenticated user profile",
)
def get_me(
    current_user: UserPublicRecord = Depends(get_current_user_profile),
) -> UserProfileResponse:
    return _to_profile(current_user)


@router.patch(
    "/me",
    response_model=UserProfileResponse,
    responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    summary="Update the currently authenticated user's profile",
)
def update_me(
    payload: UserProfileUpdateRequest,
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserProfileResponse:
    updated = auth_service.update_profile(user_id=auth_user.user_id, full_name=payload.full_name)
    return _to_profile(updated)


@router.post(
    "/change-password",
    response_model=PasswordChangeResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
    summary="Verify current password and update to a new password",
)
@limiter.limit(auth_rate_limit)
def change_password(
    request: Request,
    payload: ChangePasswordRequest,
    auth_user: RetrievalAuthContext = Depends(get_current_user_context),
    auth_service: AuthService = Depends(get_auth_service),
) -> PasswordChangeResponse:
    auth_service.change_password(
        user_id=auth_user.user_id,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    return PasswordChangeResponse(updated=True, message="Password updated successfully.")
