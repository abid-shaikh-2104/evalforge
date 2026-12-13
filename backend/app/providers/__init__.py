"""Provider factory functions used by dependencies and the worker."""

from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.providers.base import EmbeddingProvider, LLMProvider
from app.providers.embeddings import HashEmbeddingProvider
from app.providers.llm import GroqLLMProvider, MockLLMProvider


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    if settings.embedding_provider == "hash":
        return HashEmbeddingProvider(settings.embedding_dimension)
    raise ValueError(f"Unsupported embedding provider: {settings.embedding_provider}")


@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "groq":
        return GroqLLMProvider(settings)
    return MockLLMProvider()
