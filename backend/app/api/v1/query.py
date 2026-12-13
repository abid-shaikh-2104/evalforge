"""Retrieval-augmented query endpoint."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, DbSession, ExpensiveRateLimit
from app.core.config import get_settings
from app.models import TRACE_KIND_QUERY, TRACE_STATUS_SUCCEEDED
from app.providers import get_embedding_provider, get_llm_provider
from app.providers.base import EmbeddingProvider, LLMProvider
from app.schemas.query import QueryRequest, QueryResponse, RetrievedChunkRead
from app.services import identity, query, traces
from app.services.traces import TraceEventInput

router = APIRouter(tags=["query"])

EmbeddingDep = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]
LLMDep = Annotated[LLMProvider, Depends(get_llm_provider)]


@router.post("/projects/{project_id}/query", response_model=QueryResponse)
def query_project(
    project_id: uuid.UUID,
    payload: QueryRequest,
    db: DbSession,
    current_user: CurrentUser,
    embedding_provider: EmbeddingDep,
    llm_provider: LLMDep,
    _rate: ExpensiveRateLimit,
) -> QueryResponse:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    top_k = payload.top_k or get_settings().retrieval_top_k
    try:
        result = query.answer_query(
            db,
            owner=current_user,
            project=project,
            question=payload.question,
            top_k=top_k,
            embedding_provider=embedding_provider,
            llm_provider=llm_provider,
        )
    except Exception as exc:  # noqa: BLE001 - record failure trace, then surface error
        db.rollback()
        traces.record_failed_trace(
            db,
            project=project,
            kind=TRACE_KIND_QUERY,
            question=payload.question,
            error=traces.safe_error(exc),
        )
        raise

    trace = traces.record_trace(
        db,
        project=project,
        kind=TRACE_KIND_QUERY,
        status=TRACE_STATUS_SUCCEEDED,
        question=payload.question,
        answer=result.answer,
        provider=result.provider,
        model=result.model,
        usage=result.usage,
        retrieval_ms=result.retrieval_ms,
        generation_ms=result.generation_ms,
        latency_ms=result.latency_ms,
        chunks=traces.chunk_payload(result.chunks),
        events=[
            TraceEventInput(
                name="retrieval",
                status=TRACE_STATUS_SUCCEEDED,
                duration_ms=result.retrieval_ms,
                detail={"chunk_count": len(result.chunks)},
            ),
            TraceEventInput(
                name="generation",
                status=TRACE_STATUS_SUCCEEDED,
                duration_ms=result.generation_ms,
                detail={"provider": result.provider, "model": result.model},
            ),
        ],
    )

    return QueryResponse(
        question=payload.question,
        answer=result.answer,
        provider=result.provider,
        model=result.model,
        usage=result.usage,
        retrieval_ms=result.retrieval_ms,
        generation_ms=result.generation_ms,
        latency_ms=result.latency_ms,
        chunks=[
            RetrievedChunkRead(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                filename=chunk.filename,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                score=round(chunk.score, 6),
            )
            for chunk in result.chunks
        ],
        trace_id=trace.id,
    )
