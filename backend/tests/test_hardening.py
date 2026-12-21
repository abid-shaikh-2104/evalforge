from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.jobs.database import enqueue_job
from app.jobs.runner import run_next_job
from app.jobs.sqs import SQSJobQueue
from app.models import Job

from tests.helpers import FakeStorage, unique_email
from tests.test_experiments import (
    _add_example,
    _create_dataset,
    _create_experiment,
    _create_project,
    _headers,
    _register_and_token,
)


class FakeSQSClient:
    def __init__(self) -> None:
        self.queues: dict[str, str] = {}
        self.sent: list[dict[str, object]] = []
        self.deleted: list[str] = []
        self._receipt = 0

    def create_queue(self, QueueName: str) -> dict[str, str]:
        url = f"https://sqs.local/000000000000/{QueueName}"
        self.queues[QueueName] = url
        return {"QueueUrl": url}

    def get_queue_url(self, QueueName: str) -> dict[str, str]:
        return {"QueueUrl": self.queues[QueueName]}

    def send_message(
        self, QueueUrl: str, MessageBody: str, DelaySeconds: int = 0
    ) -> dict[str, str]:
        self.sent.append(
            {
                "queue": QueueUrl,
                "body": json.loads(MessageBody),
                "delay": DelaySeconds,
            }
        )
        return {"MessageId": str(uuid.uuid4())}

    def receive_message(
        self,
        QueueUrl: str,
        MaxNumberOfMessages: int,
        WaitTimeSeconds: int,
        VisibilityTimeout: int,
    ) -> dict[str, object]:
        del MaxNumberOfMessages, WaitTimeSeconds, VisibilityTimeout
        for index, message in enumerate(self.sent):
            if message["queue"] == QueueUrl:
                self.sent.pop(index)
                self._receipt += 1
                return {
                    "Messages": [
                        {
                            "Body": json.dumps(message["body"]),
                            "ReceiptHandle": f"receipt-{self._receipt}",
                        }
                    ]
                }
        return {}

    def delete_message(self, QueueUrl: str, ReceiptHandle: str) -> dict[str, object]:
        del QueueUrl
        self.deleted.append(ReceiptHandle)
        return {}


def test_database_queue_retries_then_fails(client, db_session, monkeypatch) -> None:
    from app.jobs import handlers

    def _always_fail(db, payload, storage):
        del db, payload, storage
        raise RuntimeError("boom")

    monkeypatch.setitem(handlers.HANDLERS, "always_fail", _always_fail)

    job = enqueue_job(
        db_session,
        job_type="always_fail",
        payload={},
        max_attempts=2,
    )
    db_session.commit()
    job_id = job.id

    assert run_next_job(db_session, storage=FakeStorage()) is True
    db_session.expire_all()
    first = db_session.get(Job, job_id)
    assert first is not None
    assert first.status == "queued"
    assert first.attempts == 1
    assert first.error

    first.available_at = datetime.now(UTC)
    db_session.commit()

    assert run_next_job(db_session, storage=FakeStorage()) is True
    db_session.expire_all()
    second = db_session.get(Job, job_id)
    assert second is not None
    assert second.status == "failed"
    assert second.attempts == 2
    assert second.finished_at is not None


def test_unknown_job_type_fails_with_clear_error(client, db_session) -> None:
    job = enqueue_job(db_session, job_type="does_not_exist", payload={}, max_attempts=1)
    db_session.commit()
    job_id = job.id

    assert run_next_job(db_session, storage=FakeStorage()) is True
    db_session.expire_all()
    failed = db_session.get(Job, job_id)
    assert failed is not None
    assert failed.status == "failed"
    assert "No handler registered" in (failed.error or "")


def test_sqs_queue_publishes_retries_and_dead_letters(client, db_session) -> None:
    fake = FakeSQSClient()
    settings = Settings(
        database_url="postgresql+psycopg://evalforge:evalforge@localhost:5432/evalforge",
        jwt_secret_key="test-secret-key-with-enough-length",
        environment="test",
        sqs_endpoint_url="https://sqs.local",
    )
    queue = SQSJobQueue(db_session, settings=settings, client=fake)

    job = queue.enqueue(
        job_type="noop",
        payload={"value": 1},
        idempotency_key="sqs-test-1",
        max_attempts=2,
    )
    assert "evalforge-jobs" in fake.queues
    assert len(fake.sent) == 1
    assert fake.sent[0]["body"] == {"job_id": str(job.id)}

    claimed = queue.claim()
    assert claimed is not None
    assert claimed.id == job.id
    assert claimed.status == "running"
    assert claimed.attempts == 1

    queue.reject(job.id, "temporary failure")
    db_session.expire_all()
    requeued = db_session.get(Job, job.id)
    assert requeued is not None
    assert requeued.status == "queued"
    assert any(message["delay"] >= 0 for message in fake.sent if isinstance(message["delay"], int))
    assert fake.deleted

    requeued.available_at = datetime.now(UTC)
    db_session.commit()

    claimed_again = queue.claim()
    assert claimed_again is not None
    assert claimed_again.attempts == 2

    queue.reject(job.id, "permanent failure")
    db_session.expire_all()
    dead = db_session.get(Job, job.id)
    assert dead is not None
    assert dead.status == "failed"
    assert any(message["queue"].endswith("evalforge-jobs-dlq") for message in fake.sent)
    assert any(
        message["body"].get("error") == "permanent failure"
        for message in fake.sent
        if isinstance(message["body"], dict)
    )


def test_sqs_duplicate_enqueue_does_not_publish_twice(client, db_session) -> None:
    fake = FakeSQSClient()
    settings = Settings(
        database_url="postgresql+psycopg://evalforge:evalforge@localhost:5432/evalforge",
        jwt_secret_key="test-secret-key-with-enough-length",
        environment="test",
        sqs_endpoint_url="https://sqs.local",
    )
    queue = SQSJobQueue(db_session, settings=settings, client=fake)

    first = queue.enqueue(
        job_type="noop", payload={}, idempotency_key="sqs-duplicate", max_attempts=1
    )
    second = queue.enqueue(
        job_type="noop", payload={}, idempotency_key="sqs-duplicate", max_attempts=1
    )
    assert first.id == second.id
    assert len(fake.sent) == 1


def _sqs_queue(db_session, fake: FakeSQSClient) -> SQSJobQueue:
    settings = Settings(
        database_url="postgresql+psycopg://evalforge:evalforge@localhost:5432/evalforge",
        jwt_secret_key="test-secret-key-with-enough-length",
        environment="test",
        sqs_endpoint_url="https://sqs.local",
    )
    return SQSJobQueue(db_session, settings=settings, client=fake)


def test_sqs_acknowledge_completes_job_and_deletes_message(client, db_session) -> None:
    fake = FakeSQSClient()
    queue = _sqs_queue(db_session, fake)

    job = queue.enqueue(job_type="noop", payload={}, max_attempts=1)
    claimed = queue.claim()
    assert claimed is not None
    assert claimed.id == job.id

    queue.acknowledge(job.id)
    db_session.expire_all()
    completed = db_session.get(Job, job.id)
    assert completed is not None
    assert completed.status == "succeeded"
    assert completed.finished_at is not None
    assert fake.deleted


def test_sqs_claim_recovers_job_when_notification_is_lost(client, db_session) -> None:
    fake = FakeSQSClient()
    queue = _sqs_queue(db_session, fake)

    job = queue.enqueue(job_type="noop", payload={}, max_attempts=1)
    # Simulate a lost or never-published notification.
    fake.sent.clear()

    claimed = queue.claim()
    assert claimed is not None
    assert claimed.id == job.id
    assert claimed.status == "running"


def test_sqs_discards_malformed_notification_then_recovers_job(client, db_session) -> None:
    fake = FakeSQSClient()
    queue = _sqs_queue(db_session, fake)

    job = queue.enqueue(job_type="noop", payload={}, max_attempts=1)
    queue_url = fake.sent[0]["queue"]
    fake.sent.clear()
    fake.sent.append({"queue": queue_url, "body": {"unexpected": "shape"}, "delay": 0})

    claimed = queue.claim()
    assert claimed is not None
    assert claimed.id == job.id
    assert fake.deleted, "the malformed message should be discarded"


def test_security_headers_and_request_id(client, monkeypatch) -> None:
    from app.api.v1 import health as health_module

    monkeypatch.setattr(
        health_module,
        "check_database_health",
        lambda: {"database": "reachable", "pgvector": True},
    )
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Content-Security-Policy"] == "default-src 'none'"
    assert response.headers["X-Request-ID"]

    traced = client.get("/api/v1/health", headers={"X-Request-ID": "trace-123"})
    assert traced.headers["X-Request-ID"] == "trace-123"


def test_auth_rate_limit_returns_429(client) -> None:
    limiter = client.app.state.auth_rate_limiter
    limiter.enabled = True
    limiter.limit = 1
    limiter.reset()
    try:
        first = client.post(
            "/api/v1/auth/register",
            json={"email": unique_email("rate"), "password": "password123"},
        )
        assert first.status_code == 201

        second = client.post(
            "/api/v1/auth/register",
            json={"email": unique_email("rate"), "password": "password123"},
        )
        assert second.status_code == 429
        assert second.headers["Retry-After"]
    finally:
        limiter.enabled = False
        limiter.reset()


def test_expensive_rate_limit_returns_429(client, db_session) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)
    _add_example(
        client,
        headers,
        dataset_id,
        question="Rate limited question",
        expected_answer="Answer",
    )

    limiter = client.app.state.expensive_rate_limiter
    limiter.enabled = True
    limiter.limit = 2
    limiter.reset()
    try:
        for _ in range(2):
            created = _create_experiment(client, headers, project_id, dataset_id)
            assert created.status_code == 202

        blocked = _create_experiment(client, headers, project_id, dataset_id)
        assert blocked.status_code == 429
        assert blocked.headers["Retry-After"]
    finally:
        limiter.enabled = False
        limiter.reset()
