"""Rate limiting utilities using slowapi (Phase 20 Security Hardening)."""

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import settings


def rate_limit_key(request: Request) -> str:
    """Rate-limit key derived strictly from client network address (never untrusted headers)."""
    return get_remote_address(request)


def auth_rate_limit() -> str:
    return settings.RATE_LIMIT_AUTH


def upload_rate_limit() -> str:
    return settings.RATE_LIMIT_UPLOAD


def ai_rate_limit() -> str:
    return settings.RATE_LIMIT_AI


limiter = Limiter(
    key_func=rate_limit_key,
    default_limits=[settings.RATE_LIMIT_DEFAULT],
    headers_enabled=False,
    enabled=settings.RATE_LIMIT_ENABLED,
)
