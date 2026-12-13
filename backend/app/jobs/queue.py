"""Queue factory selecting the configured backend."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.jobs.base import JobQueue
from app.jobs.database import DatabaseJobQueue
from app.jobs.sqs import SQSJobQueue


def get_job_queue(db: Session) -> JobQueue:
    settings = get_settings()
    if settings.queue_backend == "sqs":
        return SQSJobQueue(db, settings=settings)
    return DatabaseJobQueue(db)
