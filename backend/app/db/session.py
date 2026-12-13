"""Database engine management and connectivity checks."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Create (and cache) the SQLAlchemy engine.

    The engine is lazy: no connection is opened until first use.
    """
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return a cached session factory bound to the application engine."""
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency that yields a database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_health() -> dict[str, object]:
    """Check that the database is reachable and pgvector is available.

    Raises the underlying exception if the database cannot be reached so the
    caller can translate it into an appropriate HTTP response.
    """
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
        has_vector = connection.execute(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
        ).scalar_one()
    return {"database": "reachable", "pgvector": bool(has_vector)}
