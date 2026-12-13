"""Trace request and response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class TraceEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    trace_id: uuid.UUID
    sequence: int
    name: str
    status: str
    duration_ms: float | None
    detail: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class TraceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    experiment_id: uuid.UUID | None
    experiment_result_id: uuid.UUID | None
    kind: str
    status: str
    question: str
    answer: str | None
    provider: str | None
    model: str | None
    usage: dict[str, int] | None
    retrieval_ms: float | None
    generation_ms: float | None
    latency_ms: float | None
    retry_count: int
    retrieved_chunks: list[dict[str, Any]]
    error: str | None
    created_at: datetime
    updated_at: datetime


class TraceDetailRead(TraceRead):
    events: list[TraceEventRead]
