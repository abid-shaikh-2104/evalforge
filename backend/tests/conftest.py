"""Shared pytest configuration and fixtures.

Tests run against a dedicated PostgreSQL database (``<DATABASE_URL db>_test``)
so application data is never touched. Each test executes inside a transaction
that is rolled back afterwards.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://evalforge:evalforge@localhost:5432/evalforge",
)
# Force test-critical settings so a local/Docker environment cannot leak in
# (e.g. RATE_LIMIT_ENABLED=true from docker-compose would cause 429s in tests).
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-with-enough-length"
os.environ["MAX_UPLOAD_BYTES"] = "1048576"
os.environ["JOB_MAX_ATTEMPTS"] = "1"
os.environ["RATE_LIMIT_ENABLED"] = "false"

import app.models  # noqa: E402, F401
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.storage import get_storage  # noqa: E402

from tests.helpers import FakeStorage  # noqa: E402

_base_url = make_url(os.environ["DATABASE_URL"])
_TEST_DB = f"{_base_url.database}_test"
_test_url = _base_url.set(database=_TEST_DB)

_admin_engine = create_engine(_base_url, isolation_level="AUTOCOMMIT")
with _admin_engine.connect() as _conn:
    _exists = _conn.execute(
        text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": _TEST_DB}
    ).scalar()
    if not _exists:
        _conn.execute(text(f'CREATE DATABASE "{_TEST_DB}"'))
_admin_engine.dispose()

engine = create_engine(_test_url)
with engine.begin() as connection:
    connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)


@pytest.fixture
def db_session() -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def fake_storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def client(db_session: Session, fake_storage: FakeStorage) -> Iterator[TestClient]:
    def _override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_storage] = lambda: fake_storage
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers() -> Callable[[str], dict[str, str]]:
    def _make(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    return _make
