from app.api.v1 import health as health_module
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health_ok(monkeypatch) -> None:
    monkeypatch.setattr(
        health_module,
        "check_database_health",
        lambda: {"database": "reachable", "pgvector": True},
    )
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "reachable", "pgvector": True}
    assert body["version"] == "0.1.0"


def test_health_degraded_without_pgvector(monkeypatch) -> None:
    monkeypatch.setattr(
        health_module,
        "check_database_health",
        lambda: {"database": "reachable", "pgvector": False},
    )
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"


def test_health_unhealthy_when_database_down(monkeypatch) -> None:
    def boom() -> dict:
        raise RuntimeError("connection refused")

    monkeypatch.setattr(health_module, "check_database_health", boom)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unhealthy"
    assert body["checks"] == {"database": "unreachable", "pgvector": False}
