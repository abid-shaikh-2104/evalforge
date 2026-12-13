"""Query schemas."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field, field_validator


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=20)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        question = value.strip()
        if not question:
            raise ValueError("Question must not be blank")
        return question


class RetrievedChunkRead(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    chunk_index: int
    content: str
    score: float


class QueryResponse(BaseModel):
    question: str
    answer: str
    provider: str
    model: str
    usage: dict[str, int] | None
    retrieval_ms: float
    generation_ms: float
    latency_ms: float
    chunks: list[RetrievedChunkRead]
    trace_id: uuid.UUID | None = None
