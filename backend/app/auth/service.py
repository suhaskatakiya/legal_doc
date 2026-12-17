"""Authentication service for registration, login, and bearer JWT authorization."""

import bcrypt

from app.auth.exceptions import AuthenticationFailedError, InactiveUserError
from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_jwt_configuration,
    verify_password,
)
from app.config import Settings, settings
from app.database.user_store import SQLUserStore, UserPublicRecord
from app.retrieval import RetrievalAuthContext

# Precomputed dummy bcrypt hash to mitigate email-enumeration timing side channels.
_DUMMY_BCRYPT_HASH = bcrypt.hashpw(b"dummy-timing-guard", bcrypt.gensalt(rounds=4)).decode("utf-8")


class AuthService:
    """Handles user registration, credential verification, and active-user JWT validation."""

    def __init__(self, user_store: SQLUserStore, *, cfg: Settings | None = None) -> None:
        self.user_store = user_store
        self.cfg = cfg or settings

    def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str = "",
    ) -> tuple[UserPublicRecord, str, int]:
        """Register a new user account and issue a signed JWT access token."""
        secret_key, algorithm, expire_minutes = validate_jwt_configuration(self.cfg)
        password_hash = hash_password(password, rounds=self.cfg.BCRYPT_ROUNDS)
        user = self.user_store.create_user(
            email=email,
            password_hash=password_hash,
            full_name=full_name,
        )
        token, expires_in = create_access_token(
            user_id=user.user_id,
            email=user.email,
            secret_key=secret_key,
            algorithm=algorithm,
            expires_minutes=expire_minutes,
        )
        return user, token, expires_in

    def login(self, *, email: str, password: str) -> tuple[UserPublicRecord, str, int]:
        """Authenticate email + password and issue a signed JWT access token."""
        secret_key, algorithm, expire_minutes = validate_jwt_configuration(self.cfg)
        auth_record = self.user_store.get_by_email(email)
        if auth_record is None:
            verify_password(password, _DUMMY_BCRYPT_HASH)
            raise AuthenticationFailedError("Invalid email or password.")

        if not verify_password(password, auth_record.password_hash):
            raise AuthenticationFailedError("Invalid email or password.")

        if not auth_record.is_active:
            raise InactiveUserError("User account is disabled.")

        user = UserPublicRecord(
            user_id=auth_record.user_id,
            email=auth_record.email,
            full_name=auth_record.full_name,
            is_active=auth_record.is_active,
            created_at=auth_record.created_at,
            updated_at=auth_record.updated_at,
        )
        token, expires_in = create_access_token(
            user_id=user.user_id,
            email=user.email,
            secret_key=secret_key,
            algorithm=algorithm,
            expires_minutes=expire_minutes,
        )
        return user, token, expires_in

    def authenticate_token(self, token: str) -> tuple[UserPublicRecord, RetrievalAuthContext]:
        """Validate bearer JWT, verify user exists & is active, and issue RetrievalAuthContext."""
        secret_key, algorithm, _ = validate_jwt_configuration(self.cfg)
        payload = decode_access_token(token, secret_key=secret_key, algorithm=algorithm)
        user_id = str(payload["sub"])
        user = self.user_store.get_by_user_id(user_id)
        if user is None:
            raise AuthenticationFailedError("Authenticated user account no longer exists.")
        if not user.is_active:
            raise InactiveUserError("User account is disabled.")
        auth_context = RetrievalAuthContext(user_id=user.user_id, verified_by_server=True)
        return user, auth_context

    def update_profile(self, *, user_id: str, full_name: str) -> UserPublicRecord:
        """Update the authenticated user's display name."""
        user = self.user_store.update_profile(user_id, full_name=full_name)
        if user is None:
            raise AuthenticationFailedError("Authenticated user account no longer exists.")
        return user

    def change_password(
        self,
        *,
        user_id: str,
        current_password: str,
        new_password: str,
    ) -> None:
        """Verify current password, enforce strength on new password, and rotate bcrypt hash."""
        auth_record = self.user_store.get_auth_by_user_id(user_id)
        if auth_record is None:
            raise AuthenticationFailedError("Authenticated user account no longer exists.")
        if not auth_record.is_active:
            raise InactiveUserError("User account is disabled.")
        if not verify_password(current_password, auth_record.password_hash):
            raise AuthenticationFailedError("Current password is incorrect.")
        new_hash = hash_password(new_password, rounds=self.cfg.BCRYPT_ROUNDS)
        self.user_store.update_password_hash(user_id, password_hash=new_hash)
