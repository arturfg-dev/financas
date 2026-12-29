"""Synthetic-only HTTP security tests. No production overrides or real credentials."""

import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from starlette.datastructures import State

from finance_app.auth import sessions
from finance_app.auth.bootstrap import bootstrap_owner, owner_credentials
from finance_app.auth.config import Policy
from finance_app.auth.defaults import initialize_preferences
from finance_app.auth.models import User
from finance_app.database import engine_for
from finance_app.main import app

BASE = "http://localhost"
API = "/api/v1/auth"
OWNER = "owner+family@example.org"


@dataclass
class Installation:
    path: Path
    password: str
    now: int

    def client(self, origin: str = BASE, peer: str = "127.0.0.1") -> TestClient:
        return TestClient(
            app, base_url=origin, headers={"origin": origin}, client=(peer, 4242)
        )

    def second(self) -> str:
        password = secrets.token_urlsafe(17)
        row = owner_credentials("b@example.org", "Pessoa B", password)
        row.pop("now")
        row["role"] = "user"
        with Session(engine_for(self.path), info={"user_id": 2}) as db, db.begin():
            user = User(
                **row,
                created_at=self.now,
                updated_at=self.now,
                password_changed_at=self.now,
            )
            db.add(user)
            db.flush()
            initialize_preferences(db, user.id)
        return password

    def execute(self, query: str, params: tuple = ()) -> list[tuple]:
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("PRAGMA foreign_keys=ON")
            return con.execute(query, params).fetchall()


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Installation:
    path = tmp_path / "auth.sqlite3"
    monkeypatch.setenv("FINANCE_DB_PATH", str(path))
    password = secrets.token_urlsafe(32)
    bootstrap_owner(path, None, OWNER, "A sintético", password)
    site = Installation(path, password, sessions.now_utc())
    monkeypatch.setattr(sessions, "now_utc", lambda: site.now)
    monkeypatch.setattr(
        app, "state", State({"auth_policy": Policy(None, 86400, 604800)})
    )
    return site


def csrf(client: TestClient) -> dict[str, str]:
    response = client.get(API + "/csrf")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return {"X-CSRF-Token": response.json()["csrf_token"]}


def sign_in(client: TestClient, password: str, email: str = OWNER) -> dict[str, str]:
    response = client.post(
        API + "/login",
        json={"email": email, "password": password},
        headers=csrf(client),
    )
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"id", "email", "display_name", "role"}
    return csrf(client)
