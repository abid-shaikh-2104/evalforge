from __future__ import annotations

import math
import uuid

from app.core.config import EMBEDDING_DIMENSION
from app.jobs.runner import run_next_job
from app.main import app
from app.models import DocumentChunk
from app.providers import get_llm_provider
from app.providers.base import LLMResult
from app.providers.embeddings import HashEmbeddingProvider
from app.providers.llm import MockLLMProvider
from app.retrieval.prompt import build_prompt
from app.retrieval.search import RetrievedChunk
from app.services.errors import UpstreamProviderError
from sqlalchemy import select

from tests.helpers import FakeStorage, unique_email


def _register_and_token(client, email: str | None = None) -> str:
    email = email or unique_email("rag")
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


def _create_project(client, headers: dict[str, str], name: str = "RAG project") -> str:
    workspace = client.post("/api/v1/workspaces", json={"name": f"{name} ws"}, headers=headers)
    assert workspace.status_code == 201
    project = client.post(
        "/api/v1/projects",
        json={"workspace_id": workspace.json()["id"], "name": name},
        headers=headers,
    )
    assert project.status_code == 201
    return project.json()["id"]


def _upload(client, headers: dict[str, str], project_id: str, *, filename: str, text: str) -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/documents",
        files={"file": (filename, text.encode("utf-8"), "text/plain")},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _ask(client, headers: dict[str, str], project_id: str, question: str, **extra):
    return client.post(
        f"/api/v1/projects/{project_id}/query",
        json={"question": question, **extra},
        headers=headers,
    )


def test_hash_embeddings_are_deterministic_and_normalised() -> None:
    provider = HashEmbeddingProvider(64)
    first = provider.embed(["cosine similarity over vector chunks"])[0]
    second = provider.embed(["cosine similarity over vector chunks"])[0]
    unrelated = provider.embed(["sourdough starter and bread flour"])[0]

    assert first == second
    assert len(first) == 64
    assert math.isclose(sum(value * value for value in first), 1.0, rel_tol=1e-9)
    assert first != unrelated


def test_hash_embeddings_score_related_text_higher() -> None:
    provider = HashEmbeddingProvider(EMBEDDING_DIMENSION)
    query = provider.embed(["cosine similarity ranks vector chunks"])[0]
    related = provider.embed(["Vector search uses cosine similarity to rank chunks."])[0]
    unrelated = provider.embed(["Sourdough bread needs flour and a starter."])[0]

    def dot(left: list[float], right: list[float]) -> float:
        return sum(a * b for a, b in zip(left, right, strict=True))

    assert dot(query, related) > dot(query, unrelated)


def test_build_prompt_includes_context_and_question() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            filename="guide.txt",
            chunk_index=0,
            content="Cosine similarity compares two vectors by their angle.",
            score=0.9,
        )
    ]
    prompt = build_prompt("How is similarity measured?", chunks, max_context_chars=500)

    assert "How is similarity measured?" in prompt.user
    assert "Cosine similarity compares two vectors" in prompt.context
    assert "[1] guide.txt (chunk 0)" in prompt.context
    assert "only the provided context" in prompt.system


def test_mock_provider_is_deterministic_and_grounded() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            filename="guide.txt",
            chunk_index=0,
            content="Cosine similarity compares vectors. Bread requires yeast.",
            score=0.9,
        )
    ]
    prompt = build_prompt("What compares vectors?", chunks, max_context_chars=500)
    provider = MockLLMProvider()

    first = provider.generate(prompt)
    second = provider.generate(prompt)

    assert first == second
    assert first.text.startswith("Based on the retrieved context:")
    assert "Cosine similarity" in first.text

    empty_prompt = build_prompt("Anything?", [], max_context_chars=500)
    assert "enough context" in provider.generate(empty_prompt).text


def test_query_returns_answer_and_ranked_sources(
    client, db_session, fake_storage: FakeStorage
) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    related_id = _upload(
        client,
        headers,
        project_id,
        filename="retrieval.txt",
        text=(
            "Vector search uses cosine similarity to compare embeddings. "
            "Retrieval ranks the most similar chunks for a question."
        ),
    )
    _upload(
        client,
        headers,
        project_id,
        filename="baking.txt",
        text="Sourdough bread needs flour, water, salt, and a fermented starter.",
    )

    assert run_next_job(db_session, storage=fake_storage) is True
    assert run_next_job(db_session, storage=fake_storage) is True

    db_session.expire_all()
    embeddings = list(db_session.scalars(select(DocumentChunk.embedding)))
    assert embeddings
    assert all(
        embedding is not None and len(embedding) == EMBEDDING_DIMENSION for embedding in embeddings
    )

    response = _ask(
        client,
        headers,
        project_id,
        "How does cosine similarity rank vector chunks?",
        top_k=2,
    )
    assert response.status_code == 200
    body = response.json()

    assert body["provider"] == "mock"
    assert body["model"] == "deterministic-mock-v1"
    assert body["answer"]
    assert body["question"] == "How does cosine similarity rank vector chunks?"
    assert body["latency_ms"] >= 0
    assert body["chunks"]
    assert body["chunks"][0]["document_id"] == related_id
    scores = [chunk["score"] for chunk in body["chunks"]]
    assert scores == sorted(scores, reverse=True)
    assert all(chunk["filename"] in {"retrieval.txt", "baking.txt"} for chunk in body["chunks"])


def test_query_top_k_and_ownership_boundaries(
    client, db_session, fake_storage: FakeStorage
) -> None:
    owner = _headers(_register_and_token(client))
    stranger = _headers(_register_and_token(client))
    project_id = _create_project(client, owner)
    _upload(
        client,
        owner,
        project_id,
        filename="one.txt",
        text="Alpha beta gamma delta epsilon.",
    )
    _upload(
        client,
        owner,
        project_id,
        filename="two.txt",
        text="Zeta eta theta iota kappa.",
    )
    assert run_next_job(db_session, storage=fake_storage) is True
    assert run_next_job(db_session, storage=fake_storage) is True

    limited = _ask(client, owner, project_id, "beta gamma", top_k=1)
    assert limited.status_code == 200
    assert len(limited.json()["chunks"]) == 1

    assert _ask(client, stranger, project_id, "beta gamma").status_code == 404
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/query", json={"question": "beta gamma"}
        ).status_code
        == 401
    )


def test_query_without_documents_reports_insufficient_context(client) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    response = _ask(client, headers, project_id, "What is the answer?")

    assert response.status_code == 200
    body = response.json()
    assert body["chunks"] == []
    assert "enough context" in body["answer"]


def test_query_validates_question(client) -> None:
    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)

    assert _ask(client, headers, project_id, "").status_code == 422
    assert _ask(client, headers, project_id, "   ").status_code == 422


def test_query_provider_failure_returns_502(client, db_session, fake_storage: FakeStorage) -> None:
    class FailingProvider:
        name = "failing"
        model = "failing"

        def generate(self, prompt) -> LLMResult:
            raise UpstreamProviderError("LLM provider request failed")

    headers = _headers(_register_and_token(client))
    project_id = _create_project(client, headers)
    _upload(client, headers, project_id, filename="doc.txt", text="Some context for the question.")
    assert run_next_job(db_session, storage=fake_storage) is True

    app.dependency_overrides[get_llm_provider] = lambda: FailingProvider()
    response = _ask(client, headers, project_id, "What is the context?")

    assert response.status_code == 502
    assert response.json()["detail"] == "LLM provider request failed"
