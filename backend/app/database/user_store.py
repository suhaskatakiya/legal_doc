"""User persistence repository backed by SQLAlchemy (PostgreSQL & SQLite compatible)."""

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel
from sqlalchemy import select

from app.database.orm_models import UserORM
from app.database.session import DatabaseManager
from app.security.guards import validate_identifier


class DuplicateUserEmailError(ValueError):
    """Raised when attempting to register an already-registered email address."""


class UserPublicRecord(BaseModel):
    """Public user representation omitting password hashes."""

    user_id: str
    email: str
    full_name: str = ""
    is_active: bool = True
    created_at: datetime
    updated_at: datetime


class UserAuthRecord(UserPublicRecord):
    """Internal user record including bcrypt password hash for auth verification only."""

    password_hash: str


def _to_auth_record(row: UserORM) -> UserAuthRecord:
    return UserAuthRecord(
        user_id=row.user_id,
        email=row.email,
        full_name=row.full_name,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
        password_hash=row.password_hash,
    )


def _to_public_record(row: UserORM) -> UserPublicRecord:
    return UserPublicRecord(
        user_id=row.user_id,
        email=row.email,
        full_name=row.full_name,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SQLUserStore:
    """SQLAlchemy repository for application users."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def normalize_email(email: str) -> str:
        clean = (email or "").strip().lower()
        if not clean or "@" not in clean or len(clean) > 320:
            raise ValueError("Invalid email address.")
        return clean

    def create_user(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str = "",
        user_id: str | None = None,
        is_active: bool = True,
    ) -> UserPublicRecord:
        """Create a new user row enforcing unique lowercase email."""
        norm_email = self.normalize_email(email)
        uid = (
            validate_identifier(user_id, field_name="user_id")
            if user_id is not None
            else f"usr_{uuid.uuid4().hex[:16]}"
        )
        now = datetime.now(timezone.utc)
        with self.db.session_scope() as session:
            existing = session.scalar(select(UserORM).where(UserORM.email == norm_email))
            if existing is not None:
                raise DuplicateUserEmailError("An account with this email already exists.")
            row = UserORM(
                user_id=uid,
                email=norm_email,
                full_name=(full_name or "").strip()[:200],
                password_hash=password_hash,
                is_active=is_active,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.flush()
            return _to_public_record(row)

    def get_by_email(self, email: str) -> UserAuthRecord | None:
        """Fetch internal user auth record by normalized email."""
        norm_email = (email or "").strip().lower()
        if not norm_email:
            return None
        with self.db.session_scope() as session:
            row = session.scalar(select(UserORM).where(UserORM.email == norm_email))
            return _to_auth_record(row) if row else None

    def get_by_user_id(self, user_id: str) -> UserPublicRecord | None:
        """Fetch public user profile by user_id."""
        safe_uid = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            row = session.get(UserORM, safe_uid)
            return _to_public_record(row) if row else None

    def ensure_user_exists(
        self,
        *,
        user_id: str,
        email: str | None = None,
        password_hash: str = "!migrated-or-dev-placeholder",
        full_name: str = "",
        is_active: bool = True,
    ) -> UserPublicRecord:
        """Idempotently ensure a user row exists (used by JSON migration / local dev seed)."""
        safe_uid = validate_identifier(user_id, field_name="user_id")
        fallback_email = self.normalize_email(email or f"{safe_uid}@local.invalid")
        now = datetime.now(timezone.utc)
        with self.db.session_scope() as session:
            row = session.get(UserORM, safe_uid)
            if row is not None:
                return _to_public_record(row)
            row = UserORM(
                user_id=safe_uid,
                email=fallback_email,
                full_name=(full_name or safe_uid)[:200],
                password_hash=password_hash,
                is_active=is_active,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.flush()
            return _to_public_record(row)

    def set_active_status(self, user_id: str, *, is_active: bool) -> UserPublicRecord | None:
        """Activate or deactivate a user account cleanly."""
        safe_uid = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            row = session.get(UserORM, safe_uid)
            if row is None:
                return None
            row.is_active = is_active
            row.updated_at = datetime.now(timezone.utc)
            session.flush()
            return _to_public_record(row)

    def get_auth_by_user_id(self, user_id: str) -> UserAuthRecord | None:
        """Fetch internal user auth record (with hash) strictly by user_id."""
        safe_uid = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            row = session.get(UserORM, safe_uid)
            return _to_auth_record(row) if row else None

    def update_profile(self, user_id: str, *, full_name: str) -> UserPublicRecord | None:
        """Update mutable user profile fields (never email/role/password directly)."""
        safe_uid = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            row = session.get(UserORM, safe_uid)
            if row is None:
                return None
            row.full_name = (full_name or "").strip()[:200]
            row.updated_at = datetime.now(timezone.utc)
            session.flush()
            return _to_public_record(row)

    def update_password_hash(self, user_id: str, *, password_hash: str) -> bool:
        """Persist a newly hashed bcrypt password for user_id."""
        safe_uid = validate_identifier(user_id, field_name="user_id")
        with self.db.session_scope() as session:
            row = session.get(UserORM, safe_uid)
            if row is None:
                return False
            row.password_hash = password_hash
            row.updated_at = datetime.now(timezone.utc)
            session.flush()
            return True
