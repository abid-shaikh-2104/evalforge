"""Persist and query execution traces for queries and experiment examples."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    TRACE_STATUS_FAILED,
    TRACE_STATUS_SUCCEEDED,
    Project,
    Trace,
    TraceEvent,
    User,
    Workspace,
)
from app.services.errors import NotFoundError


@dataclass(frozen=True)
class TraceEventInput:
    name: str
    status: str
    duration_ms: float | None = None
    detail: dict[str, Any] | None = None


def chunk_payload(chunks: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "chunk_id": str(chunk.chunk_id),
            "document_id": str(chunk.document_id),
            "filename": chunk.filename,
            "chunk_index": chunk.chunk_index,
            "content": chunk.content,
            "score": round(chunk.score, 6),
        }
        for chunk in chunks
    ]


def safe_error(exc: Exception) -> str:
    message = str(exc).strip() or type(exc).__name__
    return f"{type(exc).__name__}: {message}"[:2000]


def record_trace(
    db: Session,
    *,
    project: Project,
    kind: str,
    status: str,
    question: str,
    answer: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    usage: dict[str, int] | None = None,
    retrieval_ms: float | None = None,
    generation_ms: float | None = None,
    latency_ms: float | None = None,
    retry_count: int = 0,
    chunks: list[dict[str, Any]] | None = None,
    error: str | None = None,
    experiment_id: uuid.UUID | None = None,
    experiment_result_id: uuid.UUID | None = None,
    events: list[TraceEventInput] | None = None,
) -> Trace:
    trace = Trace(
        project_id=project.id,
        experiment_id=experiment_id,
        experiment_result_id=experiment_result_id,
        kind=kind,
        status=status,
        question=question,
        answer=answer,
        provider=provider,
        model=model,
        usage=usage,
        retrieval_ms=retrieval_ms,
        generation_ms=generation_ms,
        latency_ms=latency_ms,
        retry_count=retry_count,
        retrieved_chunks=chunks or [],
        error=error,
    )
    db.add(trace)
    db.flush()

    for sequence, event in enumerate(events or []):
        db.add(
            TraceEvent(
                trace_id=trace.id,
                sequence=sequence,
                name=event.name,
                status=event.status,
                duration_ms=event.duration_ms,
                detail=dict(event.detail or {}),
            )
        )

    db.commit()
    db.refresh(trace)
    return trace


def record_failed_trace(
    db: Session,
    *,
    project: Project,
    kind: str,
    question: str,
    error: str,
    experiment_id: uuid.UUID | None = None,
    experiment_result_id: uuid.UUID | None = None,
    retry_count: int = 0,
) -> Trace:
    return record_trace(
        db,
        project=project,
        kind=kind,
        status=TRACE_STATUS_FAILED,
        question=question,
        error=error,
        experiment_id=experiment_id,
        experiment_result_id=experiment_result_id,
        retry_count=retry_count,
        events=[
            TraceEventInput(
                name="error",
                status=TRACE_STATUS_FAILED,
                detail={"error": error},
            )
        ],
    )


def _owned_traces(owner: User):
    return (
        select(Trace)
        .join(Project, Trace.project_id == Project.id)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(Workspace.owner_id == owner.id)
    )


def list_traces(
    db: Session,
    *,
    owner: User,
    project_id: uuid.UUID | None = None,
    experiment_id: uuid.UUID | None = None,
    kind: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> list[Trace]:
    statement = _owned_traces(owner)
    if project_id is not None:
        statement = statement.where(Trace.project_id == project_id)
    if experiment_id is not None:
        statement = statement.where(Trace.experiment_id == experiment_id)
    if kind is not None:
        statement = statement.where(Trace.kind == kind)
    if status is not None:
        statement = statement.where(Trace.status == status)
    statement = statement.order_by(Trace.created_at.desc(), Trace.id.desc()).limit(limit)
    return list(db.scalars(statement))


def get_trace(db: Session, *, owner: User, trace_id: uuid.UUID) -> Trace:
    trace = db.scalar(
        _owned_traces(owner).options(selectinload(Trace.events)).where(Trace.id == trace_id)
    )
    if trace is None:
        raise NotFoundError("Trace not found")
    return trace


def succeeded() -> str:
    return TRACE_STATUS_SUCCEEDED
