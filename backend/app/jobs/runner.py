"""Run a single queued job."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.jobs.handlers import handle_job
from app.jobs.queue import get_job_queue
from app.storage.base import ObjectStorage

logger = logging.getLogger(__name__)


def run_next_job(db: Session, *, storage: ObjectStorage) -> bool:
    """Claim and process one job. Returns ``False`` when the queue is empty."""
    queue = get_job_queue(db)
    job = queue.claim()
    if job is None:
        return False

    job_id = job.id
    job_type = job.type
    try:
        handle_job(db, job, storage)
    except Exception as exc:  # noqa: BLE001 - failures are recorded on the job
        db.rollback()
        logger.exception("Job %s (%s) failed", job_id, job_type)
        queue.reject(job_id, str(exc))
    else:
        queue.acknowledge(job_id)
        logger.info("Job %s (%s) succeeded", job_id, job_type)
    return True
