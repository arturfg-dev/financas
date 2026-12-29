from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from owner_fixture import prepare_owner

from finance_app.settings import day_in_month


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("FINANCE_DB_PATH", str(tmp_path / "finance.db"))
    return prepare_owner()


def test_end_of_month_preserves_anchor() -> None:
    assert day_in_month(2024, 2, 31) == date(2024, 2, 29)
    assert day_in_month(2025, 2, 31) == date(2025, 2, 28)
    assert day_in_month(2025, 4, 31) == date(2025, 4, 30)
    assert day_in_month(2025, 3, 31) == date(2025, 3, 31)
    with pytest.raises(ValueError):
        day_in_month(2025, 1, 32)


def test_settings_validation_and_persistence(client: TestClient) -> None:
    settings = client.get("/api/v1/settings").json()
    assert settings["onboarding"] == "new"
    settings.update(
        onboarding="completed",
        income_day_mode="fixed",
        main_income_day=31,
        main_income_amount_minor=123456,
        main_income_variable=True,
    )
    assert client.put("/api/v1/settings", json=settings).status_code == 200
    assert client.get("/api/v1/settings").json() == settings
    for invalid in (0, 32, 1.5, "31", True):
        assert (
            client.put(
                "/api/v1/settings", json={**settings, "main_income_day": invalid}
            ).status_code
            == 422
        )
    assert (
        client.put(
            "/api/v1/settings", json={**settings, "main_income_amount_minor": 1.5}
        ).status_code
        == 422
    )
    settings.update(
        onboarding="skipped", income_day_mode="irregular", main_income_day=None
    )
    assert client.put("/api/v1/settings", json=settings).status_code == 200
    assert client.get("/api/v1/settings").json()["income_day_mode"] == "irregular"


def test_categories_and_origin(client: TestClient) -> None:
    categories = client.get("/api/v1/categories").json()
    assert any(item["name"] == "Moradia" for item in categories)
    data = {
        "name": "Categoria teste",
        "kind": "expense",
        "is_archived": False,
        "sort_order": 2,
    }
    assert (
        client.post(
            "/api/v1/categories", json=data, headers={"origin": "http://evil.test"}
        ).status_code
        == 403
    )
    assert (
        client.post("/api/v1/categories", json=data, headers={"origin": ""}).status_code
        == 403
    )
    assert (
        client.post("/api/v1/categories", json={**data, "name": "  "}).status_code
        == 422
    )
    response = client.post("/api/v1/categories", json=data)
    assert response.status_code == 201
    category = response.json()
    data.update(name="Categoria editada", is_archived=True)
    assert (
        client.put(f"/api/v1/categories/{category['id']}", json=data).status_code == 200
    )
    assert any(
        item["id"] == category["id"] and item["is_archived"]
        for item in client.get("/api/v1/categories").json()
    )
    assert client.put("/api/v1/categories/99999", json=data).status_code == 404
    ids = [item["id"] for item in client.get("/api/v1/categories").json()]
    assert (
        client.put("/api/v1/categories/order", json={"ids": ids[:-1]}).status_code
        == 422
    )
    assert (
        client.put(
            "/api/v1/categories/order", json={"ids": list(reversed(ids))}
        ).status_code
        == 200
    )
    assert [item["id"] for item in client.get("/api/v1/categories").json()] == list(
        reversed(ids)
    )
