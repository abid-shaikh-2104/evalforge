"""Trace listing and inspection endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.trace import TraceDetailRead, TraceRead
from app.services import identity, traces

router = APIRouter(tags=["traces"])


@router.get(
    "/projects/{project_id}/traces",
    response_model=list[TraceRead],
)
def list_project_traces(
    project_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    kind: Annotated[str | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
    experiment_id: Annotated[uuid.UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TraceRead]:
    project = identity.get_project(db, owner=current_user, project_id=project_id)
    records = traces.list_traces(
        db,
        owner=current_user,
        project_id=project.id,
        experiment_id=experiment_id,
        kind=kind,
        status=status,
        limit=limit,
    )
    return [TraceRead.model_validate(record) for record in records]


@router.get("/traces/{trace_id}", response_model=TraceDetailRead)
def get_trace(
    trace_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
) -> TraceDetailRead:
    trace = traces.get_trace(db, owner=current_user, trace_id=trace_id)
    return TraceDetailRead.model_validate(trace)
