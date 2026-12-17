"""Phase 18 authentication package (bcrypt, PyJWT, and user identity enforcement)."""

from app.auth.exceptions import (
    AuthConfigurationError,
    AuthError,
    AuthenticationFailedError,
    InactiveUserError,
    PasswordValidationError,
)
from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_jwt_configuration,
    validate_password_strength,
    verify_password,
)
from app.auth.service import AuthService

__all__ = [
    "AuthConfigurationError",
    "AuthError",
    "AuthService",
    "AuthenticationFailedError",
    "InactiveUserError",
    "PasswordValidationError",
    "create_access_token",
    "decode_access_token",
    "hash_password",
    "validate_jwt_configuration",
    "validate_password_strength",
    "verify_password",
]
