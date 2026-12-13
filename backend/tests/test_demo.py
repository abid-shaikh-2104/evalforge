from __future__ import annotations

from app.core.config import get_settings
from app.seed_demo import DEMO_EXAMPLES, seed_demo

from tests.helpers import unique_email


def _demo_session(client) -> dict[str, str]:
    response = client.post("/api/v1/demo/session")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["demo"] is True
    assert body["read_only"] is True
    assert body["expires_in"] > 0
    return {"Authorization": f"Bearer {body['access_token']}"}


def test_demo_status_and_session_require_seed(client, db_session) -> None:
    status = client.get("/api/v1/demo")
    assert status.status_code == 200
    assert status.json()["enabled"] is True
    assert status.json()["seeded"] is False
    assert status.json()["read_only"] is True
    assert status.json()["registration_enabled"] is True

    missing = client.post("/api/v1/demo/session")
    assert missing.status_code == 503

    assert seed_demo(db_session) is True

    seeded = client.get("/api/v1/demo").json()
    assert seeded["seeded"] is True
    assert seeded["demo_email"] == get_settings().demo_email

    headers = _demo_session(client)
    workspaces = client.get("/api/v1/workspaces", headers=headers)
    assert workspaces.status_code == 200
    assert len(workspaces.json()) == 1
    assert workspaces.json()[0]["name"] == "EvalForge Demo"

    projects = client.get("/api/v1/projects", headers=headers)
    assert projects.status_code == 200
    assert projects.json()[0]["name"] == "Support Copilot"


def test_demo_user_is_read_only(client, db_session) -> None:
    seed_demo(db_session)
    headers = _demo_session(client)

    blocked = client.post(
        "/api/v1/workspaces",
        json={"name": "Should not be created"},
        headers=headers,
    )
    assert blocked.status_code == 403
    assert "read-only" in blocked.json()["detail"].lower()

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["is_demo"] is True

    dashboard = client.get("/api/v1/dashboard/stats", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["project_count"] == 1
    assert dashboard.json()["experiment_count"] == 2

    experiments = client.get(
        f"/api/v1/projects/{projects_id(client, headers)}/experiments",
        headers=headers,
    )
    assert experiments.status_code == 200
    assert len(experiments.json()) == 2
    assert all(item["status"] == "succeeded" for item in experiments.json())


def projects_id(client, headers: dict[str, str]) -> str:
    return client.get("/api/v1/projects", headers=headers).json()[0]["id"]


def test_demo_seed_is_idempotent_and_resettable(client, db_session) -> None:
    assert seed_demo(db_session) is True
    assert seed_demo(db_session) is False

    headers = _demo_session(client)
    project_id = projects_id(client, headers)
    before = client.get(f"/api/v1/projects/{project_id}/traces", headers=headers).json()
    assert len(before) >= 3

    assert seed_demo(db_session, reset=True) is True
    headers = _demo_session(client)
    project_id = projects_id(client, headers)
    after = client.get(f"/api/v1/projects/{project_id}/traces", headers=headers).json()
    assert len(after) >= 3


def test_demo_disabled_hides_session(client) -> None:
    settings = get_settings()
    settings.demo_enabled = False
    try:
        status = client.get("/api/v1/demo")
        assert status.status_code == 200
        assert status.json()["enabled"] is False
        assert status.json()["seeded"] is False
        assert status.json()["registration_enabled"] is True

        session = client.post("/api/v1/demo/session")
        assert session.status_code == 404
    finally:
        settings.demo_enabled = True


def test_registration_can_be_disabled(client) -> None:
    settings = get_settings()
    settings.allow_registration = False
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={"email": unique_email("closed"), "password": "password123"},
        )
        assert response.status_code == 403
        assert "disabled" in response.json()["detail"].lower()
    finally:
        settings.allow_registration = True


def test_demo_seed_creates_documents_and_examples(client, db_session) -> None:
    from app.models import Dataset, Document, DocumentChunk
    from sqlalchemy import func, select

    seed_demo(db_session)

    assert db_session.scalar(select(func.count()).select_from(Document)) == 3
    assert db_session.scalar(select(func.count()).select_from(DocumentChunk)) >= 6
    assert db_session.scalar(select(func.count()).select_from(Dataset)) == 1

    headers = _demo_session(client)
    project_id = projects_id(client, headers)
    documents = client.get(f"/api/v1/projects/{project_id}/documents", headers=headers).json()
    assert len(documents) == 3
    assert all(document["status"] == "indexed" for document in documents)

    dataset_id = client.get(f"/api/v1/projects/{project_id}/datasets", headers=headers).json()[0][
        "id"
    ]
    examples = client.get(f"/api/v1/datasets/{dataset_id}/examples", headers=headers).json()
    assert len(examples) == len(DEMO_EXAMPLES)
