"""Password hashing (bcrypt) and JWT creation/verification (PyJWT) utilities."""

from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

import bcrypt
import jwt

from app.auth.exceptions import (
    AuthConfigurationError,
    AuthenticationFailedError,
    PasswordValidationError,
)
from app.config import Settings, settings
from app.security.guards import SecurityValidationError, validate_identifier

_ALLOWED_JWT_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})
_WEAK_SECRET_LITERALS = frozenset(
    {
        "changeme",
        "change-me",
        "secret",
        "dev-secret",
        "test-secret",
        "your-secret-key",
        "replace-with-random-secret",
    }
)


def validate_password_strength(password: str) -> str:
    """Validate password requirements and bcrypt's 72-byte UTF-8 ceiling."""
    if not isinstance(password, str) or not password:
        raise PasswordValidationError("Password is required.")
    if len(password) < 8:
        raise PasswordValidationError("Password must be at least 8 characters long.")
    if len(password.encode("utf-8")) > 72:
        raise PasswordValidationError("Password must not exceed 72 UTF-8 bytes.")
    has_letter = any(ch.isalpha() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    if not (has_letter and has_digit):
        raise PasswordValidationError(
            "Password must include at least one letter and one digit."
        )
    return password


def hash_password(plain_password: str, *, rounds: int | None = None) -> str:
    """Hash a validated password with bcrypt."""
    validated = validate_password_strength(plain_password)
    cost = settings.BCRYPT_ROUNDS if rounds is None else rounds
    hashed = bcrypt.hashpw(
        validated.encode("utf-8"),
        bcrypt.gensalt(rounds=cost),
    )
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify plaintext password against stored bcrypt hash safely in constant time."""
    if not plain_password or not password_hash or not password_hash.startswith("$2"):
        return False
    plain_bytes = plain_password.encode("utf-8")
    if len(plain_bytes) > 72:
        return False
    try:
        return bcrypt.checkpw(plain_bytes, password_hash.encode("utf-8"))
    except ValueError:
        return False


def validate_jwt_configuration(cfg: Settings | None = None) -> tuple[str, str, int]:
    """Fail closed if JWT secret or algorithm configuration is missing or weak."""
    active_cfg = cfg or settings
    try:
        active_cfg.validate_runtime_security()
    except ValueError as exc:
        raise AuthConfigurationError(str(exc)) from exc

    algorithm = (active_cfg.JWT_ALGORITHM or "").strip()
    if algorithm not in _ALLOWED_JWT_ALGORITHMS:
        raise AuthConfigurationError("Unsupported JWT signing algorithm configured.")

    key = (active_cfg.JWT_SECRET_KEY or "").strip()
    min_len = 32 if active_cfg.APP_ENV == "production" else 16
    weak_substrings = ("changeme", "change-me", "your-secret-key", "replace-with-random")
    if (
        len(key) < min_len
        or key.lower() in _WEAK_SECRET_LITERALS
        or any(sub in key.lower() for sub in weak_substrings)
        or (active_cfg.APP_ENV == "production" and len(set(key)) < 8)
    ):
        raise AuthConfigurationError(
            f"JWT_SECRET_KEY must be configured with at least {min_len} strong characters."
        )
    return key, algorithm, active_cfg.JWT_ACCESS_TOKEN_EXPIRE_MINUTES


def create_access_token(
    *,
    user_id: str,
    email: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_minutes: int = 60,
) -> tuple[str, int]:
    """Issue a signed HS256/384/512 JWT access token and return (token, ttl_seconds)."""
    if algorithm not in _ALLOWED_JWT_ALGORITHMS:
        raise AuthConfigurationError("Unsupported JWT algorithm.")
    safe_uid = validate_identifier(user_id, field_name="user_id")
    now = datetime.now(timezone.utc)
    ttl_seconds = int(expires_minutes * 60)
    exp = now + timedelta(seconds=ttl_seconds)
    payload: dict[str, Any] = {
        "sub": safe_uid,
        "email": email,
        "token_type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret_key, algorithm=algorithm)
    return token, ttl_seconds


def decode_access_token(
    token: str,
    *,
    secret_key: str,
    algorithm: str = "HS256",
) -> dict[str, Any]:
    """Decode and strictly verify JWT signature, algorithm, expiration, and subject."""
    if algorithm not in _ALLOWED_JWT_ALGORITHMS:
        raise AuthConfigurationError("Unsupported JWT algorithm.")
    clean = (token or "").strip()
    if not clean:
        raise AuthenticationFailedError("Authentication token is missing.")
    try:
        payload = jwt.decode(
            clean,
            secret_key,
            algorithms=[algorithm],
            options={"require": ["sub", "exp", "iat", "token_type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationFailedError("Authentication token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationFailedError("Invalid authentication token.") from exc

    if payload.get("token_type") != "access":
        raise AuthenticationFailedError("Invalid token type.")
    try:
        payload["sub"] = validate_identifier(str(payload["sub"]), field_name="sub")
    except SecurityValidationError as exc:
        raise AuthenticationFailedError("Invalid token subject.") from exc
    return payload
