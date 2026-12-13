from __future__ import annotations

from app.jobs.runner import run_next_job

from tests.helpers import FakeStorage, unique_email


def _register_and_token(client, email: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    assert response.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def _headers(auth_headers, token: str) -> dict[str, str]:
    return auth_headers(token)


def test_project_crud_and_ownership_boundaries(client, auth_headers) -> None:
    owner_token = _register_and_token(client, unique_email("owner"))
    stranger_token = _register_and_token(client, unique_email("stranger"))
    owner = _headers(auth_headers, owner_token)
    stranger = _headers(auth_headers, stranger_token)

    workspace_response = client.post(
        "/api/v1/workspaces", json={"name": "Owner workspace"}, headers=owner
    )
    assert workspace_response.status_code == 201
    workspace_id = workspace_response.json()["id"]

    project_response = client.post(
        "/api/v1/projects",
        json={"workspace_id": workspace_id, "name": "RAG eval"},
        headers=owner,
    )
    assert project_response.status_code == 201
    project = project_response.json()
    project_id = project["id"]

    # Owner can read and list.
    assert client.get(f"/api/v1/projects/{project_id}", headers=owner).status_code == 200
    assert len(client.get("/api/v1/projects", headers=owner).json()) == 1

    # Stranger sees nothing and cannot touch the resources.
    assert client.get("/api/v1/workspaces", headers=stranger).json() == []
    assert client.get("/api/v1/projects", headers=stranger).json() == []
    assert client.get(f"/api/v1/workspaces/{workspace_id}", headers=stranger).status_code == 404
    assert client.get(f"/api/v1/projects/{project_id}", headers=stranger).status_code == 404
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}",
            json={"name": "Hijacked"},
            headers=stranger,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/projects/{project_id}", headers=stranger).status_code == 404
    assert (
        client.post(
            "/api/v1/projects",
            json={"workspace_id": workspace_id, "name": "Injected"},
            headers=stranger,
        ).status_code
        == 404
    )

    # Owner can update and delete.
    update = client.patch(
        f"/api/v1/projects/{project_id}",
        json={"name": "Renamed", "description": "updated"},
        headers=owner,
    )
    assert update.status_code == 200
    assert update.json()["name"] == "Renamed"

    assert client.delete(f"/api/v1/projects/{project_id}", headers=owner).status_code == 204
    assert client.get(f"/api/v1/projects/{project_id}", headers=owner).status_code == 404


def test_deleting_workspace_cascades_projects(client, auth_headers) -> None:
    token = _register_and_token(client, unique_email("cascade"))
    headers = _headers(auth_headers, token)

    workspace_id = client.post("/api/v1/workspaces", json={"name": "Temp"}, headers=headers).json()[
        "id"
    ]
    client.post(
        "/api/v1/projects",
        json={"workspace_id": workspace_id, "name": "Child"},
        headers=headers,
    )

    assert client.delete(f"/api/v1/workspaces/{workspace_id}", headers=headers).status_code == 204
    assert client.get("/api/v1/projects", headers=headers).json() == []


def test_requires_authentication(client) -> None:
    assert client.get("/api/v1/workspaces").status_code == 401
    assert client.get("/api/v1/projects").status_code == 401


def test_observability_resources_enforce_ownership(client, db_session) -> None:
    owner_token = _register_and_token(client, unique_email("obs-owner"))
    stranger_token = _register_and_token(client, unique_email("obs-stranger"))
    owner = {"Authorization": f"Bearer {owner_token}"}
    stranger = {"Authorization": f"Bearer {stranger_token}"}

    workspace_id = client.post(
        "/api/v1/workspaces", json={"name": "Owner workspace"}, headers=owner
    ).json()["id"]
    project_id = client.post(
        "/api/v1/projects",
        json={"workspace_id": workspace_id, "name": "Private project"},
        headers=owner,
    ).json()["id"]
    dataset_id = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        json={"name": "Private dataset"},
        headers=owner,
    ).json()["id"]
    client.post(
        f"/api/v1/datasets/{dataset_id}/examples",
        json={"question": "Private question", "expected_answer": "Private answer"},
        headers=owner,
    )
    experiment = client.post(
        f"/api/v1/projects/{project_id}/experiments",
        json={"dataset_id": dataset_id},
        headers=owner,
    )
    assert experiment.status_code == 202
    experiment_id = experiment.json()["id"]
    assert run_next_job(db_session, storage=FakeStorage()) is True

    query = client.post(
        f"/api/v1/projects/{project_id}/query",
        json={"question": "Private question"},
        headers=owner,
    )
    assert query.status_code == 200
    trace_id = query.json()["trace_id"]
    assert trace_id

    assert (
        client.get(f"/api/v1/projects/{project_id}/experiments", headers=stranger).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/experiments",
            json={"dataset_id": dataset_id},
            headers=stranger,
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/experiments/{experiment_id}", headers=stranger).status_code == 404
    assert (
        client.get(f"/api/v1/experiments/{experiment_id}/results", headers=stranger).status_code
        == 404
    )
    assert (
        client.get(
            "/api/v1/experiments/compare",
            params={
                "base_experiment_id": experiment_id,
                "candidate_experiment_id": experiment_id,
            },
            headers=stranger,
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/projects/{project_id}/traces", headers=stranger).status_code == 404
    assert client.get(f"/api/v1/traces/{trace_id}", headers=stranger).status_code == 404
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/query",
            json={"question": "Private question"},
            headers=stranger,
        ).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/datasets/{dataset_id}/examples", headers=stranger).status_code == 404
    )

    stranger_stats = client.get("/api/v1/dashboard/stats", headers=stranger).json()
    assert stranger_stats["workspace_count"] == 0
    assert stranger_stats["project_count"] == 0
    assert stranger_stats["experiment_count"] == 0
    assert stranger_stats["document_count"] == 0
