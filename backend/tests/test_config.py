import pytest
from app.core.config import Settings
from pydantic import ValidationError

JWT = "test-secret-key-with-enough-length"


def test_valid_settings_load() -> None:
    settings = Settings(
        database_url="postgresql+psycopg://user:pass@localhost:5432/evalforge",
        jwt_secret_key=JWT,
        cors_origins="http://localhost:5173, http://example.com",
        _env_file=None,
    )
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert settings.cors_origin_list == ["http://localhost:5173", "http://example.com"]


def test_non_postgres_url_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url="sqlite:///local.db",
            jwt_secret_key=JWT,
            _env_file=None,
        )


def test_missing_database_url_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(jwt_secret_key=JWT, _env_file=None)


def test_short_jwt_secret_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+psycopg://user:pass@localhost:5432/evalforge",
            jwt_secret_key="short",
            _env_file=None,
        )
