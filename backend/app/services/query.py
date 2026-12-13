"""Answer questions with retrieval-augmented generation."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Project, User
from app.providers.base import EmbeddingProvider, LLMProvider
from app.retrieval.prompt import build_prompt
from app.retrieval.search import RetrievedChunk, search_similar_chunks


@dataclass(frozen=True)
class QueryAnswer:
    answer: str
    provider: str
    model: str
    usage: dict[str, int] | None
    retrieval_ms: float
    generation_ms: float
    latency_ms: float
    chunks: list[RetrievedChunk]


def answer_query(
    db: Session,
    *,
    owner: User,
    project: Project,
    question: str,
    top_k: int,
    embedding_provider: EmbeddingProvider,
    llm_provider: LLMProvider,
    max_context_chars: int | None = None,
) -> QueryAnswer:
    settings = get_settings()
    started = perf_counter()

    query_embedding = embedding_provider.embed([question])[0]
    chunks = search_similar_chunks(
        db,
        owner=owner,
        project_id=project.id,
        query_embedding=query_embedding,
        top_k=top_k,
    )
    retrieval_ms = (perf_counter() - started) * 1000

    prompt = build_prompt(
        question,
        chunks,
        max_context_chars=max_context_chars or settings.max_context_chars,
    )
    generation_started = perf_counter()
    result = llm_provider.generate(prompt)
    generation_ms = (perf_counter() - generation_started) * 1000

    return QueryAnswer(
        answer=result.text,
        provider=result.provider,
        model=result.model,
        usage=result.usage,
        retrieval_ms=round(retrieval_ms, 2),
        generation_ms=round(generation_ms, 2),
        latency_ms=round(retrieval_ms + generation_ms, 2),
        chunks=chunks,
    )
