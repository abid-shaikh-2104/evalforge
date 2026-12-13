"""Aggregated dashboard statistics across a user's workspaces."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.models import (
    DOCUMENT_STATUS_INDEXED,
    EXPERIMENT_STATUS_FAILED,
    EXPERIMENT_STATUS_QUEUED,
    EXPERIMENT_STATUS_RUNNING,
    EXPERIMENT_STATUS_SUCCEEDED,
    Document,
    Experiment,
    Project,
    Workspace,
)

router = APIRouter(tags=["dashboard"])


class DashboardStats(BaseModel):
    workspace_count: int
    project_count: int
    document_count: int
    indexed_document_count: int
    experiment_count: int
    succeeded_experiment_count: int
    failed_experiment_count: int
    running_experiment_count: int
    queued_experiment_count: int


def _count(db, statement) -> int:  # type: ignore[no-untyped-def]
    return int(db.scalar(statement) or 0)


@router.get("/dashboard/stats", response_model=DashboardStats)
def get_dashboard_stats(db: DbSession, current_user: CurrentUser) -> DashboardStats:
    project_ids = (
        select(Project.id)
        .join(Workspace, Project.workspace_id == Workspace.id)
        .where(Workspace.owner_id == current_user.id)
    )
    experiment_counts = dict(
        db.execute(
            select(Experiment.status, func.count(Experiment.id))
            .where(Experiment.project_id.in_(project_ids))
            .group_by(Experiment.status)
        ).all()
    )

    return DashboardStats(
        workspace_count=_count(
            db, select(func.count(Workspace.id)).where(Workspace.owner_id == current_user.id)
        ),
        project_count=_count(
            db,
            select(func.count(Project.id))
            .join(Workspace, Project.workspace_id == Workspace.id)
            .where(Workspace.owner_id == current_user.id),
        ),
        document_count=_count(
            db,
            select(func.count(Document.id)).where(Document.project_id.in_(project_ids)),
        ),
        indexed_document_count=_count(
            db,
            select(func.count(Document.id)).where(
                Document.project_id.in_(project_ids),
                Document.status == DOCUMENT_STATUS_INDEXED,
            ),
        ),
        experiment_count=sum(experiment_counts.values()),
        succeeded_experiment_count=experiment_counts.get(EXPERIMENT_STATUS_SUCCEEDED, 0),
        failed_experiment_count=experiment_counts.get(EXPERIMENT_STATUS_FAILED, 0),
        running_experiment_count=experiment_counts.get(EXPERIMENT_STATUS_RUNNING, 0),
        queued_experiment_count=experiment_counts.get(EXPERIMENT_STATUS_QUEUED, 0),
    )
