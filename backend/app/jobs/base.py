"""Queue abstraction shared by database and (future) SQS adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.models import Job


class JobQueue(ABC):
    @abstractmethod
    def enqueue(
        self,
        *,
        job_type: str,
        payload: dict[str, object],
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ) -> Job:
        """Persist a job for later processing."""

    @abstractmethod
    def claim(self) -> Job | None:
        """Atomically claim the next runnable job, if any."""

    @abstractmethod
    def acknowledge(self, job_id: object) -> None:
        """Mark a claimed job as successfully completed."""

    @abstractmethod
    def reject(self, job_id: object, error: str) -> None:
        """Record a failure and either retry or mark the job failed."""
