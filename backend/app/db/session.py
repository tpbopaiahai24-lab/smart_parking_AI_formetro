from functools import lru_cache
from collections.abc import Generator
from fastapi import HTTPException
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session, sessionmaker
from app.core.config import settings


def postgres_url():
    if not settings.database_url:
        raise ValueError("DATABASE_URL is not configured")
    try:
        url = make_url(settings.database_url)
    except (ArgumentError, ValueError):
        raise ValueError("Invalid DATABASE_URL") from None
    if url.drivername not in ("postgres", "postgresql", "postgresql+psycopg"):
        raise ValueError("DATABASE_URL must use PostgreSQL")
    # Require TLS by default. Honor an explicit disable only for local servers.
    sslmode = url.query.get("sslmode", "require")
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if sslmode == "disable" and url.host in local_hosts:
        pass
    elif sslmode not in ("require", "verify-ca", "verify-full"):
        sslmode = "require"
    return url.set(drivername="postgresql+psycopg").update_query_dict({"sslmode": sslmode})


def is_sqlite():
    return (settings.database_url or "").startswith("sqlite")


def sqlite_engine():
    """Single-computer use. Relative paths are resolved against backend/, not the current folder."""
    url = make_url(settings.database_url)
    if url.database and url.database != ":memory:" and not Path(url.database).is_absolute():
        url = url.set(database=str(Path(__file__).resolve().parents[2] / url.database))
    engine = create_engine(url, hide_parameters=True, connect_args={"timeout": 15, "check_same_thread": False})

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")      # readers do not block the video worker
        connection.execute("PRAGMA synchronous=NORMAL")
    return engine


def postgres_engine():
    """Engine for the configured database. SQLite URLs are served by sqlite_engine."""
    if is_sqlite():
        return sqlite_engine()
    return create_engine(postgres_url(), pool_pre_ping=True, pool_size=5, max_overflow=5,
                         hide_parameters=True,
                         connect_args={"connect_timeout": 5, "prepare_threshold": None})


@lru_cache
def session_factory():
    return sessionmaker(bind=postgres_engine(), expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    try:
        factory = session_factory()
    except (ValueError, ImportError):
        raise HTTPException(503, "Database is not configured") from None
    with factory() as session:
        yield session
