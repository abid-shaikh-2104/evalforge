from __future__ import annotations

import csv
import io
from types import SimpleNamespace

from app.services import datasets

from tests.helpers import unique_email


def _register_and_token(client, email: str | None = None) -> str:
    email = email or unique_email("datasets")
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


def _create_project(client, headers: dict[str, str]) -> str:
    workspace = client.post("/api/v1/workspaces", json={"name": "Dataset ws"}, headers=headers)
    assert workspace.status_code == 201
    project = client.post(
        "/api/v1/projects",
        json={"workspace_id": workspace.json()["id"], "name": "Dataset project"},
        headers=headers,
    )
    assert project.status_code == 201
    return project.json()["id"]


def _create_dataset(client, headers: dict[str, str], project_id: str, name: str = "QA set") -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        json={"name": name, "description": "Examples"},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _csv_bytes(rows: list[dict[str, str]], headers: list[str] | None = None) -> bytes:
    buffer = io.StringIO()
    fieldnames = headers or ["question", "expected_answer", "reference_context", "metadata"]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key, "") for key in fieldnames})
    return buffer.getvalue().encode("utf-8")


def _import(client, headers, dataset_id: str, data: bytes, filename: str = "examples.csv"):
    return client.post(
        f"/api/v1/datasets/{dataset_id}/import",
        files={"file": (filename, data, "text/csv")},
        headers=headers,
    )


def test_dataset_crud_and_duplicate_names(client) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    created = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        json={"name": "  RAG QA  ", "description": "Questions"},
        headers=headers,
    )
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "RAG QA"
    assert body["example_count"] == 0
    dataset_id = body["id"]

    duplicate = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        json={"name": "rag qa"},
        headers=headers,
    )
    assert duplicate.status_code == 409

    listed = client.get(f"/api/v1/projects/{project_id}/datasets", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [dataset_id]

    updated = client.patch(
        f"/api/v1/datasets/{dataset_id}",
        json={"name": "RAG QA v2", "description": None},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "RAG QA v2"

    assert client.delete(f"/api/v1/datasets/{dataset_id}", headers=headers).status_code == 204
    assert client.get(f"/api/v1/datasets/{dataset_id}", headers=headers).status_code == 404


def test_example_crud_and_validation(client) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)

    created = client.post(
        f"/api/v1/datasets/{dataset_id}/examples",
        json={
            "question": "What is cosine similarity?",
            "expected_answer": "A measure of vector angle.",
            "reference_context": "Cosine similarity compares vectors.",
            "metadata": {"difficulty": "easy"},
        },
        headers=headers,
    )
    assert created.status_code == 201
    example = created.json()
    assert example["metadata"] == {"difficulty": "easy"}
    example_id = example["id"]

    listed = client.get(f"/api/v1/datasets/{dataset_id}/examples", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["question"] == "What is cosine similarity?"

    updated = client.patch(
        f"/api/v1/dataset-examples/{example_id}",
        json={"question": "  What does cosine similarity measure?  ", "metadata": {"tag": "v2"}},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["question"] == "What does cosine similarity measure?"
    assert updated.json()["metadata"] == {"tag": "v2"}

    blank = client.patch(
        f"/api/v1/dataset-examples/{example_id}",
        json={"question": "   "},
        headers=headers,
    )
    assert blank.status_code == 422

    dataset = client.get(f"/api/v1/datasets/{dataset_id}", headers=headers).json()
    assert dataset["example_count"] == 1

    assert (
        client.delete(f"/api/v1/dataset-examples/{example_id}", headers=headers).status_code == 204
    )
    assert client.get(f"/api/v1/datasets/{dataset_id}/examples", headers=headers).json() == []


def test_csv_import_reports_valid_invalid_and_duplicates(client) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)

    data = _csv_bytes(
        [
            {
                "question": "What is vector search?",
                "expected_answer": "Similarity search over embeddings.",
                "reference_context": "Vectors and cosine.",
                "metadata": '{"source": "guide"}',
            },
            {
                "question": "What is vector search?",
                "expected_answer": "Duplicate question.",
            },
            {
                "question": "",
                "expected_answer": "Missing question.",
            },
            {
                "question": "What is RAG?",
                "expected_answer": "Retrieval-augmented generation.",
                "metadata": '{"source": "notes"}',
            },
        ]
    )
    response = _import(client, headers, dataset_id, data)
    assert response.status_code == 200
    result = response.json()
    assert result["total_rows"] == 4
    assert result["imported"] == 2
    assert result["skipped_duplicates"] == 1
    assert result["invalid_row_count"] == 1
    assert result["invalid_rows"][0]["row"] == 4
    assert "question is required" in result["invalid_rows"][0]["error"]

    examples = client.get(f"/api/v1/datasets/{dataset_id}/examples", headers=headers).json()
    assert len(examples) == 2
    by_question = {example["question"]: example for example in examples}
    assert by_question["What is vector search?"]["metadata"] == {"source": "guide"}
    assert by_question["What is RAG?"]["metadata"] == {"source": "notes"}

    again = _import(client, headers, dataset_id, data).json()
    assert again["imported"] == 0
    assert again["skipped_duplicates"] == 3
    assert again["invalid_row_count"] == 1

    dataset = client.get(f"/api/v1/datasets/{dataset_id}", headers=headers).json()
    assert dataset["example_count"] == 2


def test_csv_import_header_and_file_validation(client) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)

    missing_column = _csv_bytes([{"question": "Q"}], headers=["question", "metadata"])
    response = _import(client, headers, dataset_id, missing_column)
    assert response.status_code == 422
    assert "expected_answer" in response.json()["detail"]

    duplicate_header = b"question,expected_answer,question\nQ,A,B\n"
    assert _import(client, headers, dataset_id, duplicate_header).status_code == 422

    assert _import(client, headers, dataset_id, b"", filename="empty.csv").status_code == 422
    assert _import(client, headers, dataset_id, b"q,a", filename="data.txt").status_code == 422

    invalid_metadata = _csv_bytes(
        [{"question": "Q", "expected_answer": "A", "metadata": "{not json"}]
    )
    result = _import(client, headers, dataset_id, invalid_metadata).json()
    assert result["imported"] == 0
    assert result["invalid_row_count"] == 1
    assert "metadata must be valid JSON" in result["invalid_rows"][0]["error"]


def test_csv_import_row_limit(client, monkeypatch) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    dataset_id = _create_dataset(client, headers, project_id)

    monkeypatch.setattr(
        datasets,
        "get_settings",
        lambda: SimpleNamespace(max_dataset_import_bytes=1024 * 1024, max_dataset_import_rows=2),
    )
    data = _csv_bytes(
        [
            {"question": "Q1", "expected_answer": "A1"},
            {"question": "Q2", "expected_answer": "A2"},
            {"question": "Q3", "expected_answer": "A3"},
        ]
    )
    response = _import(client, headers, dataset_id, data)
    assert response.status_code == 422
    assert "row import limit" in response.json()["detail"]


def test_dataset_and_example_ownership_boundaries(client) -> None:
    owner = _headers(_register_and_token(client))
    stranger = _headers(_register_and_token(client))
    project_id = _create_project(client, owner)
    dataset_id = _create_dataset(client, owner, project_id)

    created = client.post(
        f"/api/v1/datasets/{dataset_id}/examples",
        json={"question": "Q", "expected_answer": "A"},
        headers=owner,
    ).json()

    assert (
        client.get(f"/api/v1/projects/{project_id}/datasets", headers=stranger).status_code == 404
    )
    assert client.get(f"/api/v1/datasets/{dataset_id}", headers=stranger).status_code == 404
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/datasets",
            json={"name": "Injected"},
            headers=stranger,
        ).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/datasets/{dataset_id}/examples", headers=stranger).status_code == 404
    )
    assert (
        client.post(
            f"/api/v1/datasets/{dataset_id}/examples",
            json={"question": "Q2", "expected_answer": "A2"},
            headers=stranger,
        ).status_code
        == 404
    )
    assert (
        _import(
            client,
            stranger,
            dataset_id,
            _csv_bytes([{"question": "Q", "expected_answer": "A"}]),
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/dataset-examples/{created['id']}",
            json={"question": "Hacked"},
            headers=stranger,
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/dataset-examples/{created['id']}", headers=stranger).status_code
        == 404
    )
