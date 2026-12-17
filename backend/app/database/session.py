"""SQLAlchemy engine and session management supporting PostgreSQL and SQLite."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database.base import Base


def _is_sqlite_url(database_url: str) -> bool:
    return database_url.strip().lower().startswith("sqlite")


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    if not _is_sqlite_url(database_url):
        return
    if database_url in {"sqlite://", "sqlite:///:memory:"}:
        return
    raw_path = database_url.split("sqlite:///", 1)[-1].split("?", 1)[0]
    if raw_path and raw_path != ":memory:":
        path = Path(raw_path)
        if not path.is_absolute():
            path = settings.resolve_path(path)
        path.parent.mkdir(parents=True, exist_ok=True)


def create_configured_engine(
    database_url: str | None = None,
    *,
    echo: bool | None = None,
) -> Engine:
    """Create a SQLAlchemy Engine tuned for either PostgreSQL or SQLite."""
    url = (database_url or settings.DATABASE_URL).strip()
    use_echo = settings.DATABASE_ECHO if echo is None else echo

    kwargs: dict[str, Any] = {
        "echo": use_echo,
        "future": True,
        "pool_pre_ping": True,
    }

    if _is_sqlite_url(url):
        _ensure_sqlite_parent_dir(url)
        connect_args: dict[str, Any] = {"check_same_thread": False}
        kwargs["connect_args"] = connect_args
        if ":memory:" in url or url == "sqlite://":
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_size"] = settings.DATABASE_POOL_SIZE
        kwargs["max_overflow"] = settings.DATABASE_MAX_OVERFLOW

    engine = create_engine(url, **kwargs)

    if _is_sqlite_url(url):

        @event.listens_for(engine, "connect")
        def _set_sqlite_foreign_keys(dbapi_conn: Any, _connection_record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


class DatabaseManager:
    """Manages SQLAlchemy Engine, SessionLocal factory, and schema initialization."""

    def __init__(
        self,
        *,
        database_url: str | None = None,
        echo: bool | None = None,
        auto_create_tables: bool = False,
    ) -> None:
        self.database_url = (database_url or settings.DATABASE_URL).strip()
        self.engine = create_configured_engine(self.database_url, echo=echo)
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
        if auto_create_tables:
            self.create_tables()

    @property
    def dialect_name(self) -> str:
        return self.engine.dialect.name

    def create_tables(self) -> None:
        """Create all Phase 16 tables if they do not exist (imports ORM models cleanly)."""
        import app.database.orm_models  # noqa: F401

        Base.metadata.create_all(bind=self.engine)

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        """Provide a transactional SQLAlchemy Session with automatic commit/rollback."""
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def dispose(self) -> None:
        """Dispose all pooled database connections on shutdown."""
        self.engine.dispose()
