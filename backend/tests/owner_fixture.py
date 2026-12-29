"""Synthetic installation with real cookies and CSRF."""

import secrets
from pathlib import Path

from fastapi.testclient import TestClient

from finance_app.auth.bootstrap import bootstrap_owner
from finance_app.database import database_path
from finance_app.main import app


def login(password: str, email: str = "owner@example.org") -> TestClient:
    client = TestClient(
        app, base_url="http://localhost", headers={"origin": "http://localhost"}
    )
    api = "/api/v1/auth"

    def challenge() -> str:
        return str(client.get(api + "/csrf").json()["csrf_token"])

    response = client.post(
        api + "/login",
        headers={"X-CSRF-Token": challenge()},
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    client.headers.update({"X-CSRF-Token": challenge()})
    return client


def prepare_owner(source: Path | None = None) -> TestClient:
    password = secrets.token_urlsafe(24)
    bootstrap_owner(database_path(), source, "owner@example.org", "Sintético", password)
    return login(password)
