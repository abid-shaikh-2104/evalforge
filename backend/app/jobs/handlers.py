"""Job handler registry."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.models import Job
from app.services import documents, experiments
from app.storage.base import ObjectStorage

Handler = Callable[[Session, dict[str, object], ObjectStorage], None]


class UnknownJobTypeError(Exception):
    """Raised when a claimed job has no registered handler."""


def _process_document(db: Session, payload: dict[str, object], storage: ObjectStorage) -> None:
    document_id = payload.get("document_id")
    if not isinstance(document_id, str):
        raise ValueError("process_document job is missing a document_id")
    documents.process_document(db, document_id=uuid.UUID(document_id), storage=storage)


def _run_experiment(db: Session, payload: dict[str, object], storage: ObjectStorage) -> None:
    del storage
    experiment_id = payload.get("experiment_id")
    if not isinstance(experiment_id, str):
        raise ValueError("run_experiment job is missing an experiment_id")
    experiments.run_experiment(db, experiment_id=uuid.UUID(experiment_id))


HANDLERS: dict[str, Handler] = {
    documents.PROCESS_DOCUMENT_JOB: _process_document,
    experiments.RUN_EXPERIMENT_JOB: _run_experiment,
}


def handle_job(db: Session, job: Job, storage: ObjectStorage) -> None:
    handler = HANDLERS.get(job.type)
    if handler is None:
        raise UnknownJobTypeError(f"No handler registered for job type {job.type!r}")
    handler(db, job.payload, storage)
