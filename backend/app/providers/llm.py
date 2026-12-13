"""LLM providers: a deterministic mock and a hosted Groq (OpenAI-compatible) client."""

from __future__ import annotations

import logging
import re

import httpx

from app.core.config import Settings
from app.providers.base import LLMResult, Prompt
from app.services.errors import UpstreamProviderError

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_CONTEXT_HEADER_RE = re.compile(r"^\[\d+\]")


class MockLLMProvider:
    """Deterministic, credential-free generator used for local development and tests."""

    name = "mock"
    model = "deterministic-mock-v1"

    def generate(self, prompt: Prompt) -> LLMResult:
        if not prompt.context.strip() or prompt.context.strip().startswith("(no relevant"):
            return LLMResult(
                text="I don't have enough context to answer that question.",
                provider=self.name,
                model=self.model,
            )

        question_tokens = set(_TOKEN_RE.findall(prompt.question.lower()))
        body = "\n".join(
            line for line in prompt.context.splitlines() if not _CONTEXT_HEADER_RE.match(line)
        )
        sentences = [part.strip() for part in _SENTENCE_RE.split(body) if part.strip()]
        scored = []
        for position, sentence in enumerate(sentences):
            tokens = set(_TOKEN_RE.findall(sentence.lower()))
            overlap = len(tokens & question_tokens)
            scored.append((overlap, -position, sentence))
        scored.sort(reverse=True)
        selected = [sentence for overlap, _, sentence in scored if overlap > 0][:2]
        if not selected:
            selected = sentences[:1]
        if not selected:
            return LLMResult(
                text="I don't have enough context to answer that question.",
                provider=self.name,
                model=self.model,
            )
        return LLMResult(
            text=f"Based on the retrieved context: {' '.join(selected)}",
            provider=self.name,
            model=self.model,
        )


class GroqLLMProvider:
    """Hosted generation through Groq's OpenAI-compatible chat completions API."""

    name = "groq"

    def __init__(self, settings: Settings) -> None:
        self.model = settings.groq_model
        self._api_base = settings.groq_api_base.rstrip("/")
        self._api_key = settings.groq_api_key
        self._timeout = settings.llm_timeout_seconds
        self._temperature = settings.llm_temperature

    def generate(self, prompt: Prompt) -> LLMResult:
        if not self._api_key:
            raise UpstreamProviderError("LLM provider is not configured")
        payload = {
            "model": self.model,
            "temperature": self._temperature,
            "messages": [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": prompt.user},
            ],
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                response = client.post(
                    f"{self._api_base}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            logger.warning("Groq request failed: %s", type(exc).__name__)
            raise UpstreamProviderError("LLM provider request failed") from exc

        if response.status_code >= 400:
            logger.warning("Groq returned HTTP %s", response.status_code)
            raise UpstreamProviderError("LLM provider request failed")

        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            logger.warning("Groq returned an unexpected response body")
            raise UpstreamProviderError("LLM provider returned an invalid response") from exc

        raw_usage = data.get("usage") or {}
        usage = {
            key: int(raw_usage[key])
            for key in ("prompt_tokens", "completion_tokens", "total_tokens")
            if isinstance(raw_usage.get(key), int)
        }
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            usage=usage or None,
        )
