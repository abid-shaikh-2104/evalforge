"""PostgreSQL-backed job queue."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.jobs.base import JobQueue
from app.models import (
    JOB_STATUS_FAILED,
    JOB_STATUS_QUEUED,
    JOB_STATUS_RUNNING,
    JOB_STATUS_SUCCEEDED,
    Job,
)


def enqueue_job(
    db: Session,
    *,
    job_type: str,
    payload: dict[str, object],
    idempotency_key: str | None = None,
    max_attempts: int | None = None,
) -> Job:
    """Add a queued job to the session without committing.

    When ``idempotency_key`` matches an existing job, that job is returned instead
    of inserting a duplicate.
    """
    if idempotency_key is not None:
        existing = db.scalar(select(Job).where(Job.idempotency_key == idempotency_key))
        if existing is not None:
            return existing

    settings = get_settings()
    job = Job(
        type=job_type,
        status=JOB_STATUS_QUEUED,
        payload=payload,
        idempotency_key=idempotency_key,
        max_attempts=max_attempts if max_attempts is not None else settings.job_max_attempts,
    )
    db.add(job)
    db.flush()
    return job


class DatabaseJobQueue(JobQueue):
    def __init__(self, session: Session) -> None:
        self._session = session

    def enqueue(
        self,
        *,
        job_type: str,
        payload: dict[str, object],
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ) -> Job:
        job = enqueue_job(
            self._session,
            job_type=job_type,
            payload=payload,
            idempotency_key=idempotency_key,
            max_attempts=max_attempts,
        )
        self._session.commit()
        self._session.refresh(job)
        return job

    def claim(self) -> Job | None:
        now = datetime.now(UTC)
        job = self._session.scalar(
            select(Job)
            .where(Job.status == JOB_STATUS_QUEUED, Job.available_at <= now)
            .order_by(Job.available_at, Job.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            self._session.commit()
            return None

        job.status = JOB_STATUS_RUNNING
        job.attempts += 1
        job.locked_at = now
        self._session.commit()
        self._session.refresh(job)
        return job

    def acknowledge(self, job_id: object) -> None:
        job = self._session.get(Job, _as_uuid(job_id))
        if job is None:
            return
        job.status = JOB_STATUS_SUCCEEDED
        job.finished_at = datetime.now(UTC)
        job.locked_at = None
        self._session.commit()

    def reject(self, job_id: object, error: str) -> None:
        job = self._session.get(Job, _as_uuid(job_id))
        if job is None:
            return

        settings = get_settings()
        now = datetime.now(UTC)
        job.error = error[:2000]
        job.locked_at = None

        if job.attempts >= job.max_attempts:
            job.status = JOB_STATUS_FAILED
            job.finished_at = now
        else:
            job.status = JOB_STATUS_QUEUED
            delay = settings.job_retry_backoff_seconds * max(job.attempts, 1)
            job.available_at = now + timedelta(seconds=delay)

        self._session.commit()


def _as_uuid(value: object) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    return uuid.UUID(str(value))
