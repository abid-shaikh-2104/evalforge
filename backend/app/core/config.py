"""Application configuration and validation.

Settings are loaded from environment variables (and an optional .env file).
Required values are validated at startup so misconfiguration fails fast with a
clear message rather than surfacing later as a runtime error.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Fixed vector width for the pgvector column. Changing this requires a migration.
EMBEDDING_DIMENSION = 256


class Settings(BaseSettings):
    """Typed, validated application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_name: str = "EvalForge"
    environment: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Database (required)
    database_url: str = Field(..., description="SQLAlchemy database URL (psycopg driver).")

    # Authentication (required secret)
    jwt_secret_key: str = Field(..., min_length=16, description="Secret used to sign JWTs.")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # Redis (optional at M0, used later)
    redis_url: str = "redis://localhost:6379/0"

    # Object storage / AWS-compatible
    s3_endpoint_url: str | None = None
    s3_bucket: str = "evalforge-documents"
    aws_region: str = "us-east-1"
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None

    # CORS: stored as a comma-separated string for simple env configuration.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Document ingestion
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    chunk_size: int = Field(default=800, gt=0)
    chunk_overlap: int = Field(default=100, ge=0)

    # Background jobs
    queue_backend: Literal["database", "sqs"] = "database"
    job_poll_interval_seconds: float = Field(default=2.0, gt=0)
    job_max_attempts: int = Field(default=3, ge=1)
    job_retry_backoff_seconds: int = Field(default=5, ge=0)
    sqs_queue_name: str = "evalforge-jobs"
    sqs_endpoint_url: str | None = None
    sqs_wait_time_seconds: int = Field(default=1, ge=0, le=20)
    sqs_visibility_timeout_seconds: int = Field(default=900, ge=30)

    # Rate limiting (in-process sliding window; see docs/SECURITY.md)
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, gt=0)
    rate_limit_auth_per_window: int = Field(default=20, ge=1)
    rate_limit_expensive_per_window: int = Field(default=60, ge=1)

    # Public read-only demo
    demo_enabled: bool = True
    demo_email: str = "demo@example.com"
    demo_token_expire_minutes: int = Field(default=60, gt=0, le=1440)
    allow_registration: bool = True
    seed_demo_on_startup: bool = False

    # Embeddings
    embedding_provider: Literal["hash"] = "hash"
    embedding_dimension: int = Field(default=EMBEDDING_DIMENSION, gt=0)

    # Retrieval
    retrieval_top_k: int = Field(default=5, ge=1, le=20)
    max_context_chars: int = Field(default=6000, gt=0)

    # Datasets
    max_dataset_import_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    max_dataset_import_rows: int = Field(default=5000, gt=0)

    # Evaluation
    enable_llm_judge: bool = False

    # LLM providers
    llm_provider: Literal["mock", "groq"] = "mock"
    groq_api_key: str | None = None
    groq_api_base: str = "https://api.groq.com/openai/v1"
    groq_model: str = "llama-3.1-8b-instant"
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_temperature: float = Field(default=0.0, ge=0, le=2)

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        scheme = value.split("://", 1)[0]
        if not scheme.startswith("postgresql"):
            raise ValueError(
                "DATABASE_URL must use a PostgreSQL URL, e.g. "
                "postgresql+psycopg://user:pass@host:5432/db"
            )
        return value

    @model_validator(mode="after")
    def validate_chunking(self) -> Settings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        return self

    @model_validator(mode="after")
    def validate_providers(self) -> Settings:
        if self.llm_provider == "groq" and not self.groq_api_key:
            raise ValueError("GROQ_API_KEY is required when LLM_PROVIDER=groq")
        if self.embedding_dimension != EMBEDDING_DIMENSION:
            raise ValueError(
                f"EMBEDDING_DIMENSION must be {EMBEDDING_DIMENSION} for the current database schema"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()  # type: ignore[call-arg]
