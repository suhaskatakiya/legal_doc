"""Pydantic request and response schemas for Phase 18 authentication."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class UserRegisterRequest(BaseModel):
    """User account registration request payload."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=8, max_length=72)
    full_name: str = Field(default="", max_length=200)


class UserLoginRequest(BaseModel):
    """User login request payload."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=1, max_length=72)


class UserProfileResponse(BaseModel):
    """Public user profile returned by /auth endpoints (never contains password hashes)."""

    user_id: str
    email: str
    full_name: str
    is_active: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    """Bearer JWT token payload returned on register and login."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserProfileResponse


class UserProfileUpdateRequest(BaseModel):
    """Profile update payload for PATCH /api/v1/auth/me."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., max_length=200)


class ChangePasswordRequest(BaseModel):
    """Password rotation payload for POST /api/v1/auth/change-password."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(..., min_length=1, max_length=72)
    new_password: str = Field(..., min_length=8, max_length=72)


class PasswordChangeResponse(BaseModel):
    """Safe confirmation after password change."""

    updated: bool
    message: str
