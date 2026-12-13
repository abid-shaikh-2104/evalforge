from __future__ import annotations

from app.jobs.runner import run_next_job

from tests.helpers import FakeStorage, unique_email
from tests.test_experiments import (
    _add_example,
    _create_dataset,
    _create_experiment,
    _create_project,
    _headers,
    _register_and_token,
)


def _run_experiment(client, db_session, headers, project_id, dataset_id, **extra):
    created = _create_experiment(client, headers, project_id, dataset_id, **extra)
    assert created.status_code == 202
    assert run_next_job(db_session, storage=FakeStorage()) is True
    return created.json()["id"]


def test_compare_experiments_reports_deltas_and_examples(client, db_session) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)
    _add_example(
        client,
        headers,
        dataset_id,
        question="What is retrieval augmented generation?",
        expected_answer="RAG combines retrieval with generation.",
    )
    _add_example(
        client,
        headers,
        dataset_id,
        question="Why evaluate RAG systems?",
        expected_answer="To measure retrieval and answer quality.",
    )

    base_id = _run_experiment(
        client,
        db_session,
        headers,
        project_id,
        dataset_id,
        name="Base run",
        retrieval_top_k=2,
        metrics=["context_precision"],
    )
    candidate_id = _run_experiment(
        client,
        db_session,
        headers,
        project_id,
        dataset_id,
        name="Candidate run",
        retrieval_top_k=5,
        metrics=["context_precision"],
    )

    response = client.get(
        "/api/v1/experiments/compare",
        params={
            "base_experiment_id": base_id,
            "candidate_experiment_id": candidate_id,
        },
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()

    assert body["base_id"] == base_id
    assert body["candidate_id"] == candidate_id
    assert body["base_name"] == "Base run"
    assert body["candidate_name"] == "Candidate run"
    assert body["same_dataset"] is True
    assert body["base_example_count"] == 2
    assert body["candidate_example_count"] == 2
    assert len(body["examples"]) == 2

    deltas = {delta["name"]: delta for delta in body["metric_deltas"]}
    assert "context_precision" in deltas
    delta = deltas["context_precision"]
    assert delta["base_mean"] is not None
    assert delta["candidate_mean"] is not None
    assert delta["delta"] == round(delta["candidate_mean"] - delta["base_mean"], 6)

    diff_paths = {difference["path"] for difference in body["config_differences"]}
    assert "retrieval.top_k" in diff_paths


def test_compare_rejects_foreign_experiments(client) -> None:
    owner = _headers(_register_and_token(client))
    project_id = _create_project(client, owner)
    dataset_id = _create_dataset(client, owner, project_id)
    _add_example(
        client,
        owner,
        dataset_id,
        question="Question",
        expected_answer="Answer",
    )
    created = _create_experiment(client, owner, project_id, dataset_id)
    assert created.status_code == 202
    experiment_id = created.json()["id"]

    stranger = _headers(_register_and_token(client, unique_email("stranger")))
    response = client.get(
        "/api/v1/experiments/compare",
        params={
            "base_experiment_id": experiment_id,
            "candidate_experiment_id": experiment_id,
        },
        headers=stranger,
    )
    assert response.status_code == 404


def test_dashboard_stats_and_traces(client, db_session) -> None:
    token = _register_and_token(client)
    headers = _headers(token)
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)
    _add_example(
        client,
        headers,
        dataset_id,
        question="What is the capital of France?",
        expected_answer="Paris",
    )

    query = client.post(
        f"/api/v1/projects/{project_id}/query",
        json={"question": "What is the capital of France?"},
        headers=headers,
    )
    assert query.status_code == 200
    assert query.json()["trace_id"]

    experiment_id = _run_experiment(client, db_session, headers, project_id, dataset_id)

    traces = client.get(
        f"/api/v1/projects/{project_id}/traces",
        params={"kind": "experiment_example"},
        headers=headers,
    )
    assert traces.status_code == 200
    rows = traces.json()
    assert len(rows) == 1
    assert rows[0]["experiment_id"] == experiment_id
    assert rows[0]["status"] == "succeeded"

    detail = client.get(f"/api/v1/traces/{rows[0]['id']}", headers=headers)
    assert detail.status_code == 200
    event_names = [event["name"] for event in detail.json()["events"]]
    assert event_names == ["retrieval", "generation"]

    query_traces = client.get(
        f"/api/v1/projects/{project_id}/traces",
        params={"kind": "query"},
        headers=headers,
    )
    assert query_traces.status_code == 200
    assert len(query_traces.json()) == 1

    stats = client.get("/api/v1/dashboard/stats", headers=headers)
    assert stats.status_code == 200
    body = stats.json()
    assert body["workspace_count"] == 1
    assert body["project_count"] == 1
    assert body["experiment_count"] == 1
    assert body["succeeded_experiment_count"] == 1
    assert body["failed_experiment_count"] == 0
    assert body["document_count"] == 0
