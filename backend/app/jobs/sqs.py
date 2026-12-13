"""Amazon SQS-backed job queue.

The PostgreSQL ``jobs`` table remains the source of truth. SQS only delivers a
notification containing the job id; claiming, retries, and terminal state stay in
the database, so both queue backends share the same processing and idempotency
logic. When a message is lost or published before its transaction commits, the
worker's database fallback still picks the job up.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import UTC, datetime
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.jobs.base import JobQueue
from app.jobs.database import DatabaseJobQueue, enqueue_job
from app.models import JOB_STATUS_QUEUED, JOB_STATUS_RUNNING, Job

logger = logging.getLogger(__name__)

_MAX_DELAY_SECONDS = 900

# Worker iterations construct a fresh queue object per database session. Cache the
# boto3 client and resolved queue URLs process-wide so polling does not rebuild
# clients or call create_queue on every iteration.
_clients: dict[tuple[str, str | None, str | None, str | None], Any] = {}
_queue_urls: dict[tuple[str, str | None, str], str] = {}
_cache_lock = threading.Lock()


def _client_key(settings: Settings) -> tuple[str, str | None, str | None, str | None]:
    endpoint = settings.sqs_endpoint_url or settings.s3_endpoint_url
    return (
        settings.aws_region,
        endpoint,
        settings.aws_access_key_id,
        settings.aws_secret_access_key,
    )


class SQSJobQueue(JobQueue):
    """Publish job notifications to SQS while persisting state in PostgreSQL."""

    def __init__(
        self,
        session: Session,
        *,
        settings: Settings | None = None,
        client: Any | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._client = client
        self._pending_receipt: str | None = None
        self._pending_queue_url: str | None = None

    # -- client / queue management -------------------------------------------------

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        key = _client_key(self._settings)
        with _cache_lock:
            client = _clients.get(key)
            if client is None:
                kwargs: dict[str, Any] = {"region_name": self._settings.aws_region}
                endpoint = self._settings.sqs_endpoint_url or self._settings.s3_endpoint_url
                if endpoint:
                    kwargs["endpoint_url"] = endpoint
                if self._settings.aws_access_key_id:
                    kwargs["aws_access_key_id"] = self._settings.aws_access_key_id
                if self._settings.aws_secret_access_key:
                    kwargs["aws_secret_access_key"] = self._settings.aws_secret_access_key
                client = boto3.client("sqs", **kwargs)
                _clients[key] = client
        return client

    def _ensure_queue(self, name: str) -> str:
        endpoint = self._settings.sqs_endpoint_url or self._settings.s3_endpoint_url
        cache_key = (endpoint or "", name, self._settings.aws_region)
        with _cache_lock:
            cached = _queue_urls.get(cache_key)
        if cached is not None:
            return cached

        client = self._get_client()
        response = client.create_queue(QueueName=name)
        url = response.get("QueueUrl") or client.get_queue_url(QueueName=name)["QueueUrl"]
        with _cache_lock:
            _queue_urls[cache_key] = url
        return url

    def _queue_url(self) -> str:
        return self._ensure_queue(self._settings.sqs_queue_name)

    def _dead_letter_url(self) -> str:
        return self._ensure_queue(f"{self._settings.sqs_queue_name}-dlq")

    def _send(self, job_id: uuid.UUID, *, delay_seconds: int = 0) -> None:
        body = json.dumps({"job_id": str(job_id)})
        try:
            self._get_client().send_message(
                QueueUrl=self._queue_url(),
                MessageBody=body,
                DelaySeconds=max(0, min(delay_seconds, _MAX_DELAY_SECONDS)),
            )
        except (BotoCoreError, ClientError):
            # The job row is already committed; the worker's database fallback
            # will still process it, so enqueueing should not fail the request.
            logger.exception("Unable to publish job %s to SQS", job_id)

    def _send_to_dead_letter(self, job_id: uuid.UUID, error: str) -> None:
        body = json.dumps({"job_id": str(job_id), "error": error[:2000]})
        try:
            self._get_client().send_message(QueueUrl=self._dead_letter_url(), MessageBody=body)
        except (BotoCoreError, ClientError):
            logger.exception("Unable to publish job %s to the SQS dead-letter queue", job_id)

    def _delete_message(self) -> None:
        if self._pending_receipt is None or self._pending_queue_url is None:
            return
        receipt = self._pending_receipt
        queue_url = self._pending_queue_url
        self._pending_receipt = None
        self._pending_queue_url = None
        try:
            self._get_client().delete_message(QueueUrl=queue_url, ReceiptHandle=receipt)
        except (BotoCoreError, ClientError):
            logger.exception("Unable to delete an SQS message")

    # -- JobQueue API --------------------------------------------------------------

    def enqueue(
        self,
        *,
        job_type: str,
        payload: dict[str, object],
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ) -> Job:
        existing = None
        if idempotency_key is not None:
            existing = self._session.scalar(
                select(Job).where(Job.idempotency_key == idempotency_key)
            )

        job = enqueue_job(
            self._session,
            job_type=job_type,
            payload=payload,
            idempotency_key=idempotency_key,
            max_attempts=max_attempts,
        )
        self._session.commit()
        self._session.refresh(job)

        if existing is None:
            self._send(job.id)
        return job

    def claim(self) -> Job | None:
        self._pending_receipt = None
        self._pending_queue_url = None

        queue_url = self._queue_url()
        try:
            response = self._get_client().receive_message(
                QueueUrl=queue_url,
                MaxNumberOfMessages=1,
                WaitTimeSeconds=self._settings.sqs_wait_time_seconds,
                VisibilityTimeout=self._settings.sqs_visibility_timeout_seconds,
            )
        except (BotoCoreError, ClientError):
            logger.exception("Unable to receive a message from SQS")
            response = {}

        for message in response.get("Messages", []) or []:
            job = self._claim_message(message)
            if job is not None:
                self._pending_receipt = message.get("ReceiptHandle")
                self._pending_queue_url = queue_url
                return job
            receipt = message.get("ReceiptHandle")
            if receipt:
                try:
                    self._get_client().delete_message(QueueUrl=queue_url, ReceiptHandle=receipt)
                except (BotoCoreError, ClientError):
                    logger.exception("Unable to discard a stale SQS message")

        # Fallback: process any queued database job even if its notification was
        # lost or published before the transaction committed.
        return DatabaseJobQueue(self._session).claim()

    def _claim_message(self, message: dict[str, Any]) -> Job | None:
        try:
            body = json.loads(message.get("Body") or "{}")
            job_id = uuid.UUID(str(body["job_id"]))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            logger.warning("Discarding malformed SQS message")
            return None

        job = self._session.scalar(
            select(Job)
            .where(Job.id == job_id, Job.status == JOB_STATUS_QUEUED)
            .with_for_update(skip_locked=True)
        )
        if job is None or job.available_at > datetime.now(UTC):
            return None

        job.status = JOB_STATUS_RUNNING
        job.attempts += 1
        job.locked_at = datetime.now(UTC)
        self._session.commit()
        self._session.refresh(job)
        return job

    def acknowledge(self, job_id: object) -> None:
        DatabaseJobQueue(self._session).acknowledge(job_id)
        self._delete_message()

    def reject(self, job_id: object, error: str) -> None:
        DatabaseJobQueue(self._session).reject(job_id, error)
        job = self._session.get(Job, _as_uuid(job_id))
        if job is not None and job.status == JOB_STATUS_QUEUED:
            self._send(job.id, delay_seconds=_delay_seconds(job))
        elif job is not None:
            self._send_to_dead_letter(job.id, error)
        self._delete_message()


def _as_uuid(value: object) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    return uuid.UUID(str(value))


def _delay_seconds(job: Job) -> int:
    if job.available_at is None:
        return 0
    return int((job.available_at - datetime.now(UTC)).total_seconds())
