"""Exceptions for Phase 18 authentication and JWT verification."""


class AuthError(Exception):
    """Base error for authentication and authorization failures."""


class AuthenticationFailedError(AuthError):
    """Raised when credentials or JWT bearer tokens are missing, invalid, or expired."""


class InactiveUserError(AuthError):
    """Raised when a disabled or deactivated user attempts authentication."""


class AuthConfigurationError(AuthError):
    """Raised when server JWT or authentication configuration is missing or insecure."""


class PasswordValidationError(ValueError):
    """Raised when a supplied password violates strength or encoding rules."""
