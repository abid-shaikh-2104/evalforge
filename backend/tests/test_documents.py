from __future__ import annotations

from app.jobs.database import enqueue_job
from app.jobs.runner import run_next_job
from app.models import Job
from sqlalchemy import func, select

from tests.helpers import FakeStorage, make_pdf, unique_email


def _register_and_token(client, email: str | None = None) -> str:
    email = email or unique_email("docs")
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
    workspace = client.post("/api/v1/workspaces", json={"name": "Docs workspace"}, headers=headers)
    assert workspace.status_code == 201
    project = client.post(
        "/api/v1/projects",
        json={"workspace_id": workspace.json()["id"], "name": "Docs project"},
        headers=headers,
    )
    assert project.status_code == 201
    return project.json()["id"]


def _upload(
    client,
    headers: dict[str, str],
    project_id: str,
    *,
    filename: str,
    data: bytes,
    content_type: str,
):
    return client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": (filename, data, content_type)},
        headers=headers,
    )


def test_upload_txt_and_process_into_chunks(client, db_session, fake_storage: FakeStorage) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    text = "EvalForge grounds every answer in retrieved context. " * 200
    response = _upload(
        client,
        headers,
        project_id,
        filename="notes.txt",
        data=text.encode("utf-8"),
        content_type="text/plain",
    )
    assert response.status_code == 201
    body = response.json()
    document_id = body["id"]
    assert body["status"] == "pending"
    assert body["chunk_count"] == 0
    assert body["filename"] == "notes.txt"

    assert run_next_job(db_session, storage=fake_storage) is True

    document = client.get(f"/api/v1/documents/{document_id}", headers=headers).json()
    assert document["status"] == "indexed"
    assert document["chunk_count"] > 1
    assert document["error"] is None

    chunks = client.get(f"/api/v1/documents/{document_id}/chunks", headers=headers).json()
    assert len(chunks) == document["chunk_count"]
    assert [chunk["chunk_index"] for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk["char_count"] == len(chunk["content"]) for chunk in chunks)

    assert run_next_job(db_session, storage=fake_storage) is False


def test_upload_pdf_and_process(client, db_session, fake_storage: FakeStorage) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    response = _upload(
        client,
        headers,
        project_id,
        filename="report.pdf",
        data=make_pdf("RAG evaluation with EvalForge"),
        content_type="application/pdf",
    )
    assert response.status_code == 201
    document_id = response.json()["id"]

    assert run_next_job(db_session, storage=fake_storage) is True

    document = client.get(f"/api/v1/documents/{document_id}", headers=headers).json()
    assert document["status"] == "indexed"
    assert document["chunk_count"] == 1

    chunks = client.get(f"/api/v1/documents/{document_id}/chunks", headers=headers).json()
    assert "RAG evaluation with EvalForge" in chunks[0]["content"]


def test_invalid_uploads_are_rejected(client) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    unsupported = _upload(
        client,
        headers,
        project_id,
        filename="notes.md",
        data=b"# not supported",
        content_type="text/markdown",
    )
    assert unsupported.status_code == 422

    empty = _upload(
        client,
        headers,
        project_id,
        filename="empty.txt",
        data=b"",
        content_type="text/plain",
    )
    assert empty.status_code == 422

    fake_pdf = _upload(
        client,
        headers,
        project_id,
        filename="fake.pdf",
        data=b"this is not a pdf",
        content_type="application/pdf",
    )
    assert fake_pdf.status_code == 422


def test_upload_size_limit(client) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    response = _upload(
        client,
        headers,
        project_id,
        filename="big.txt",
        data=b"a" * (1024 * 1024 + 1),
        content_type="text/plain",
    )
    assert response.status_code == 413


def test_failed_processing_is_recorded(client, db_session, fake_storage: FakeStorage) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    response = _upload(
        client,
        headers,
        project_id,
        filename="broken.pdf",
        data=b"%PDF-1.4\nthis is not a real pdf body",
        content_type="application/pdf",
    )
    assert response.status_code == 201
    document_id = response.json()["id"]

    assert run_next_job(db_session, storage=fake_storage) is True

    document = client.get(f"/api/v1/documents/{document_id}", headers=headers).json()
    assert document["status"] == "failed"
    assert document["error"]

    db_session.expire_all()
    job = db_session.scalar(select(Job).where(Job.type == "process_document"))
    assert job is not None
    assert job.status == "failed"
    assert job.attempts == 1


def test_duplicate_enqueue_is_idempotent(client, db_session, fake_storage: FakeStorage) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    response = _upload(
        client,
        headers,
        project_id,
        filename="idempotent.txt",
        data=b"Some content for idempotency.",
        content_type="text/plain",
    )
    document_id = response.json()["id"]

    existing = db_session.scalar(select(Job))
    assert existing is not None
    duplicate = enqueue_job(
        db_session,
        job_type="process_document",
        payload={"document_id": document_id},
        idempotency_key=f"process_document:{document_id}",
    )
    assert duplicate.id == existing.id
    assert db_session.scalar(select(func.count()).select_from(Job)) == 1


def test_document_ownership_boundaries(client, db_session, fake_storage: FakeStorage) -> None:
    owner = _headers(_register_and_token(client))
    stranger = _headers(_register_and_token(client))
    project_id = _create_project(client, owner)

    response = _upload(
        client,
        owner,
        project_id,
        filename="private.txt",
        data=b"Private content.",
        content_type="text/plain",
    )
    document_id = response.json()["id"]

    assert (
        client.get(f"/api/v1/projects/{project_id}/documents", headers=stranger).status_code == 404
    )
    assert client.get(f"/api/v1/documents/{document_id}", headers=stranger).status_code == 404
    assert (
        client.get(f"/api/v1/documents/{document_id}/chunks", headers=stranger).status_code == 404
    )
    assert client.delete(f"/api/v1/documents/{document_id}", headers=stranger).status_code == 404
    assert (
        _upload(
            client,
            stranger,
            project_id,
            filename="injected.txt",
            data=b"Injected",
            content_type="text/plain",
        ).status_code
        == 404
    )


def test_delete_document_removes_storage_and_chunks(
    client, db_session, fake_storage: FakeStorage
) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    response = _upload(
        client,
        headers,
        project_id,
        filename="deletable.txt",
        data=b"Delete me after processing.",
        content_type="text/plain",
    )
    document_id = response.json()["id"]
    assert run_next_job(db_session, storage=fake_storage) is True
    assert len(fake_storage.objects) == 1

    assert client.delete(f"/api/v1/documents/{document_id}", headers=headers).status_code == 204
    assert fake_storage.objects == {}
    assert client.get(f"/api/v1/documents/{document_id}/chunks", headers=headers).status_code == 404
