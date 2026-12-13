from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.jobs.runner import run_next_job
from app.models import ExperimentResult, Job
from app.services import experiments
from sqlalchemy import func, select

from tests.helpers import FakeStorage, unique_email


def _register_and_token(client, email: str | None = None) -> str:
    email = email or unique_email("experiments")
    register = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    assert register.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_project(client, headers: dict[str, str], name: str = "Experiment project") -> str:
    workspace = client.post("/api/v1/workspaces", json={"name": f"{name} ws"}, headers=headers)
    assert workspace.status_code == 201
    project = client.post(
        "/api/v1/projects",
        json={"workspace_id": workspace.json()["id"], "name": name},
        headers=headers,
    )
    assert project.status_code == 201
    return project.json()["id"]


def _create_dataset(
    client, headers: dict[str, str], project_id: str, name: str = "Evaluation set"
) -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        json={"name": name, "description": "Snapshot test"},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _add_example(
    client,
    headers: dict[str, str],
    dataset_id: str,
    *,
    question: str,
    expected_answer: str,
    metadata: dict[str, object] | None = None,
) -> str:
    response = client.post(
        f"/api/v1/datasets/{dataset_id}/examples",
        json={
            "question": question,
            "expected_answer": expected_answer,
            "reference_context": expected_answer,
            "metadata": metadata or {},
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _create_experiment(
    client,
    headers: dict[str, str],
    project_id: str,
    dataset_id: str,
    **extra: object,
):
    return client.post(
        f"/api/v1/projects/{project_id}/experiments",
        json={"dataset_id": dataset_id, **extra},
        headers=headers,
    )


def test_experiment_snapshot_run_and_aggregate_metrics(
    client, db_session, fake_storage: FakeStorage
) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)
    _add_example(
        client,
        headers,
        dataset_id,
        question="What does vector search compare?",
        expected_answer="Vector search compares embeddings with cosine similarity.",
        metadata={"difficulty": "easy"},
    )
    _add_example(
        client,
        headers,
        dataset_id,
        question="Where are chunks stored?",
        expected_answer="Chunks and embeddings are stored in PostgreSQL.",
    )

    created = _create_experiment(
        client,
        headers,
        project_id,
        dataset_id,
        name="  First run  ",
        retrieval_top_k=3,
        metrics=["context_precision", "answer_similarity"],
    )
    assert created.status_code == 202
    body = created.json()
    experiment_id = body["id"]
    assert body["name"] == "First run"
    assert body["status"] == "queued"
    assert body["job_id"]
    assert body["example_count"] == 2
    assert body["config"]["snapshot_version"] == 1
    assert body["config"]["dataset"]["id"] == dataset_id
    assert body["config"]["dataset"]["example_count"] == 2
    assert body["config"]["retrieval"]["top_k"] == 3
    assert body["config"]["llm"]["provider"] == "mock"
    assert body["config"]["llm"]["model"] == "deterministic-mock-v1"
    assert body["config"]["evaluation"]["metrics"] == [
        "context_precision",
        "answer_similarity",
    ]
    assert body["config"]["evaluation"]["enable_llm_judge"] is False
    snapshot = body["config"]

    assert run_next_job(db_session, storage=fake_storage) is True

    db_session.expire_all()
    fetched = client.get(f"/api/v1/experiments/{experiment_id}", headers=headers)
    assert fetched.status_code == 200
    experiment = fetched.json()
    assert experiment["status"] == "succeeded"
    assert experiment["succeeded_count"] == 2
    assert experiment["failed_count"] == 0
    assert experiment["error"] is None
    assert experiment["started_at"]
    assert experiment["finished_at"]
    assert experiment["config"] == snapshot
    assert experiment["aggregate_metrics"]["metrics"]["context_precision"]["count"] == 2
    assert experiment["aggregate_metrics"]["metrics"]["context_precision"]["mean"] >= 0
    assert experiment["aggregate_metrics"]["metrics"]["answer_similarity"]["count"] == 2
    assert experiment["aggregate_metrics"]["duration_ms"] >= 0

    results = client.get(f"/api/v1/experiments/{experiment_id}/results", headers=headers)
    assert results.status_code == 200
    rows = results.json()
    assert len(rows) == 2
    assert [row["position"] for row in rows] == [0, 1]
    assert all(row["status"] == "succeeded" for row in rows)
    assert all(row["answer"] for row in rows)
    assert all(row["provider"] == "mock" for row in rows)
    by_question = {row["question"]: row for row in rows}
    lexical = by_question["What does vector search compare?"]
    assert lexical["metadata"] == {"difficulty": "easy"}
    assert set(lexical["metrics"]) == {"context_precision", "answer_similarity"}
    assert lexical["metrics"]["context_precision"]["version"] == ("context-precision-heuristic-v1")

    job = db_session.get(Job, uuid.UUID(body["job_id"]))
    assert job is not None
    assert job.status == "succeeded"


def test_duplicate_experiment_delivery_does_not_duplicate_results(
    client, db_session, fake_storage: FakeStorage
) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)
    _add_example(
        client,
        headers,
        dataset_id,
        question="How are answers evaluated?",
        expected_answer="Answers are evaluated with transparent metrics.",
    )
    created = _create_experiment(client, headers, project_id, dataset_id)
    assert created.status_code == 202
    experiment_id = uuid.UUID(created.json()["id"])
    job_id = uuid.UUID(created.json()["job_id"])

    assert run_next_job(db_session, storage=fake_storage) is True

    experiments.run_experiment(db_session, experiment_id=experiment_id)
    db_session.expire_all()
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(ExperimentResult)
            .where(ExperimentResult.experiment_id == experiment_id)
        )
        == 1
    )

    job = db_session.get(Job, job_id)
    assert job is not None
    job.status = "queued"
    job.finished_at = None
    job.available_at = datetime.now(UTC)
    db_session.commit()

    assert run_next_job(db_session, storage=fake_storage) is True
    db_session.expire_all()
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(ExperimentResult)
            .where(ExperimentResult.experiment_id == experiment_id)
        )
        == 1
    )
    assert (
        client.get(f"/api/v1/experiments/{experiment_id}", headers=headers).json()["status"]
        == "succeeded"
    )


def test_partial_example_failure_is_persisted(
    client, db_session, fake_storage: FakeStorage, monkeypatch
) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)
    _add_example(
        client,
        headers,
        dataset_id,
        question="healthy question",
        expected_answer="healthy answer",
    )
    _add_example(
        client,
        headers,
        dataset_id,
        question="failing question",
        expected_answer="failing answer",
    )
    created = _create_experiment(client, headers, project_id, dataset_id)
    assert created.status_code == 202
    experiment_id = created.json()["id"]

    real_answer_query = experiments.answer_query

    def flaky_answer_query(*args, **kwargs):
        if kwargs["question"] == "failing question":
            raise RuntimeError("provider exploded")
        return real_answer_query(*args, **kwargs)

    monkeypatch.setattr(experiments, "answer_query", flaky_answer_query)

    assert run_next_job(db_session, storage=fake_storage) is True
    db_session.expire_all()

    experiment = client.get(f"/api/v1/experiments/{experiment_id}", headers=headers)
    assert experiment.status_code == 200
    body = experiment.json()
    assert body["status"] == "failed"
    assert body["succeeded_count"] == 1
    assert body["failed_count"] == 1
    assert body["error"] == "1 of 2 examples failed"
    assert body["aggregate_metrics"]["metrics"]["faithfulness"]["count"] == 1

    rows = client.get(f"/api/v1/experiments/{experiment_id}/results", headers=headers).json()
    by_question = {row["question"]: row for row in rows}
    assert by_question["healthy question"]["status"] == "succeeded"
    assert by_question["healthy question"]["metrics"]
    assert by_question["failing question"]["status"] == "failed"
    assert by_question["failing question"]["error"].startswith("RuntimeError:")
    assert by_question["failing question"]["metrics"] == {}


def test_experiment_validation_and_ownership(client, db_session, fake_storage: FakeStorage) -> None:
    owner = _headers(_register_and_token(client))
    stranger = _headers(_register_and_token(client))
    project_id = _create_project(client, owner)
    dataset_id = _create_dataset(client, owner, project_id)
    empty_dataset_id = _create_dataset(client, owner, project_id, "Empty set")
    _add_example(
        client,
        owner,
        dataset_id,
        question="Which metric is lexical?",
        expected_answer="Context precision uses token overlap.",
    )

    empty = _create_experiment(client, owner, project_id, empty_dataset_id)
    assert empty.status_code == 422

    unknown_metric = _create_experiment(
        client, owner, project_id, dataset_id, metrics=["not_a_metric"]
    )
    assert unknown_metric.status_code == 422

    judge = _create_experiment(client, owner, project_id, dataset_id, enable_llm_judge=True)
    assert judge.status_code == 422

    foreign_project = _create_experiment(client, stranger, project_id, dataset_id)
    assert foreign_project.status_code == 404

    foreign_dataset_project = _create_project(client, owner, "Other project")
    cross_project = _create_experiment(client, owner, foreign_dataset_project, dataset_id)
    assert cross_project.status_code == 404

    created = _create_experiment(client, owner, project_id, dataset_id)
    assert created.status_code == 202
    experiment_id = created.json()["id"]

    assert client.get(f"/api/v1/experiments/{experiment_id}", headers=stranger).status_code == 404
    assert (
        client.get(f"/api/v1/experiments/{experiment_id}/results", headers=stranger).status_code
        == 404
    )
    assert client.delete(f"/api/v1/datasets/{dataset_id}", headers=owner).status_code == 409


def test_unexpected_job_failure_is_retried(
    client, db_session, fake_storage: FakeStorage, monkeypatch
) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)
    _add_example(
        client,
        headers,
        dataset_id,
        question="Retry question",
        expected_answer="Retry answer",
    )
    created = _create_experiment(client, headers, project_id, dataset_id)
    assert created.status_code == 202
    job_id = uuid.UUID(created.json()["job_id"])

    job = db_session.get(Job, job_id)
    assert job is not None
    job.max_attempts = 2
    db_session.commit()

    real_run = experiments.run_experiment

    def boom(*args, **kwargs):
        raise RuntimeError("transient infrastructure failure")

    monkeypatch.setattr(experiments, "run_experiment", boom)
    assert run_next_job(db_session, storage=fake_storage) is True

    db_session.expire_all()
    job = db_session.get(Job, job_id)
    assert job is not None
    assert job.status == "queued"
    assert job.attempts == 1
    assert "transient infrastructure failure" in (job.error or "")

    job.available_at = datetime.now(UTC)
    db_session.commit()
    monkeypatch.setattr(experiments, "run_experiment", real_run)

    assert run_next_job(db_session, storage=fake_storage) is True
    db_session.expire_all()
    job = db_session.get(Job, job_id)
    assert job is not None
    assert job.status == "succeeded"
    assert job.attempts == 2
