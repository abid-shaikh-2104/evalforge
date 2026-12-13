from __future__ import annotations

from tests.helpers import unique_email


def _register(client, email: str, password: str = "password123"):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Test User"},
    )


def _login(client, email: str, password: str = "password123"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_register_and_login_flow(client) -> None:
    email = unique_email()
    register_response = _register(client, email)
    assert register_response.status_code == 201
    body = register_response.json()
    assert body["email"] == email.lower()
    assert body["full_name"] == "Test User"
    assert "hashed_password" not in body
    assert "password" not in body

    login_response = _login(client, email)
    assert login_response.status_code == 200
    token_data = login_response.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["access_token"]

    me_response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me_response.status_code == 200
    assert me_response.json()["id"] == body["id"]


def test_duplicate_email_conflicts(client) -> None:
    email = unique_email()
    assert _register(client, email).status_code == 201
    duplicate = _register(client, email.upper())
    assert duplicate.status_code == 409


def test_login_with_wrong_password_is_rejected(client) -> None:
    email = unique_email()
    _register(client, email)
    response = _login(client, email, password="wrong-password")
    assert response.status_code == 401


def test_me_requires_valid_token(client) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert response.status_code == 401


def test_registration_validation(client) -> None:
    assert _register(client, unique_email(), password="short").status_code == 422
    assert (
        client.post(
            "/api/v1/auth/register",
            json={"email": "not-an-email", "password": "password123"},
        ).status_code
        == 422
    )
