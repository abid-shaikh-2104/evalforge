"""Provider abstractions for embeddings and text generation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class EmbeddingProvider(Protocol):
    dimension: int
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one vector per input text."""


@dataclass(frozen=True)
class Prompt:
    system: str
    user: str
    question: str
    context: str


@dataclass(frozen=True)
class LLMResult:
    text: str
    provider: str
    model: str
    usage: dict[str, int] | None = None


class LLMProvider(Protocol):
    name: str
    model: str

    def generate(self, prompt: Prompt) -> LLMResult:
        """Generate an answer for the prompt."""
