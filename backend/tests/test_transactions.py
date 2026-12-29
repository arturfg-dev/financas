from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from owner_fixture import prepare_owner

from finance_app.ledger import account_effect, totals


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("FINANCE_DB_PATH", str(tmp_path / "test.db"))
    return prepare_owner()


def test_ledger_preserves_cents_and_separates_types() -> None:
    assert (
        account_effect("transfer", 123, False) + account_effect("transfer", 123, True)
        == 0
    )
    assert account_effect("investment_contribution", 1) == -1
    assert account_effect("investment_withdrawal", 1) == 1
    result = totals(
        [
            ("income", 10001, "settled"),
            ("expense", 1, "settled"),
            ("transfer", 9000, "settled"),
            ("investment_contribution", 400, "settled"),
            ("expense", 50, "pending"),
        ]
    )
    assert (result.income, result.expense, result.investment_contribution) == (
        10001,
        1,
        400,
    )


def test_transactions_accounts_filters_and_integrity(client: TestClient) -> None:
    account = {
        "name": "Conta teste",
        "kind": "checking",
        "opening_balance_minor": 10000,
        "opening_balance_date": "2020-01-01",
        "is_archived": False,
    }
    first = client.post("/api/v1/accounts", json=account).json()
    second = client.post(
        "/api/v1/accounts",
        json={**account, "name": "Segunda", "opening_balance_minor": 0},
    ).json()
    third = client.post(
        "/api/v1/accounts",
        json={**account, "name": "Desconhecida", "opening_balance_minor": None},
    ).json()
    assert third["balance_minor"] is None
    cat = next(
        item
        for item in client.get("/api/v1/categories").json()
        if item["kind"] == "expense"
    )
    data = {
        "kind": "expense",
        "description": "Café sintético",
        "amount_minor": 1234,
        "currency": "BRL",
        "account_id": first["id"],
        "destination_account_id": None,
        "category_id": cat["id"],
        "payment_method": "pix",
        "transaction_date": "2025-01-01",
        "settlement_date": "2025-01-01",
        "status": "settled",
    }
    assert (
        client.post(
            "/api/v1/transactions", json={**data, "amount_minor": 12.5}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/transactions", json={**data, "payment_method": "credit"}
        ).status_code
        == 422
    )
    expense = client.post("/api/v1/transactions", json=data)
    assert expense.status_code == 201
    transfer = {
        **data,
        "kind": "transfer",
        "description": "Transferência teste",
        "amount_minor": 1000,
        "category_id": None,
        "destination_account_id": second["id"],
    }
    assert (
        client.post(
            "/api/v1/transactions",
            json={**transfer, "destination_account_id": first["id"]},
        ).status_code
        == 422
    )
    assert client.post("/api/v1/transactions", json=transfer).status_code == 201
    investment = {
        **data,
        "kind": "investment_contribution",
        "description": "Aporte teste",
        "category_id": None,
        "amount_minor": 500,
    }
    assert client.post("/api/v1/transactions", json=investment).status_code == 201
    filtered = client.get(
        "/api/v1/transactions",
        params={
            "start": "2025-01-01",
            "end": "2025-01-31",
            "category_id": cat["id"],
            "kind": "expense",
        },
    ).json()
    assert len(filtered["items"]) == 1 and filtered["totals_minor"]["expense"] == "1234"
    all_items = client.get("/api/v1/transactions").json()
    assert all_items["totals_minor"]["expense"] == "1234"
    assert all_items["totals_minor"]["investment_contribution"] == "500"
    balances = {
        item["id"]: item["balance_minor"]
        for item in client.get("/api/v1/accounts").json()
    }
    assert balances[first["id"]] == "7266" and balances[second["id"]] == "1000"
    assert (
        client.put(
            f"/api/v1/accounts/{first['id']}",
            json={**account, "opening_balance_minor": 20000},
        ).status_code
        == 422
    )
    assert (
        client.put(
            f"/api/v1/accounts/{first['id']}",
            json={
                **account,
                "opening_balance_date": "2025-02-01",
                "confirm_opening_change": True,
            },
        ).status_code
        == 422
    )
    assert (
        client.put(
            f"/api/v1/accounts/{third['id']}",
            json={
                **account,
                "name": "Desconhecida",
                "opening_balance_minor": 0,
                "confirm_opening_change": True,
            },
        ).json()["balance_minor"]
        == "0"
    )
    assert (
        len(
            client.get(
                "/api/v1/transactions", params={"account_id": second["id"]}
            ).json()["items"]
        )
        == 1
    )
    assert (
        client.post(
            "/api/v1/transactions", json={**data, "settlement_date": "2019-01-01"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/transactions",
            json={
                **data,
                "status": "pending",
                "description": "Outro pendente",
                "settlement_date": None,
                "amount_minor": 99,
            },
        ).status_code
        == 201
    )
    assert (
        client.get("/api/v1/transactions", params={"status": "pending"}).json()[
            "totals_minor"
        ]["expense"]
        == "0"
    )
    assert (
        client.post(
            "/api/v1/transactions",
            json={**investment, "kind": "investment_withdrawal", "amount_minor": 75},
        ).status_code
        == 201
    )
    assert (
        client.get("/api/v1/transactions").json()["totals_minor"][
            "investment_withdrawal"
        ]
        == "75"
    )
    assert (
        client.put(
            f"/api/v1/categories/{cat['id']}",
            json={
                "name": cat["name"],
                "kind": "income",
                "is_archived": False,
                "sort_order": 0,
            },
        ).status_code
        == 422
    )
    expense_id = expense.json()["id"]
    assert (
        client.put(
            f"/api/v1/transactions/{expense_id}", json={**data, "amount_minor": 1235}
        ).status_code
        == 200
    )
    assert client.delete(f"/api/v1/transactions/{expense_id}").status_code == 204
    assert not client.get("/api/v1/transactions", params={"search": "Café"}).json()[
        "items"
    ]
    assert (
        client.put(
            f"/api/v1/accounts/{first['id']}", json={**account, "is_archived": True}
        ).status_code
        == 200
    )
    assert client.post("/api/v1/transactions", json=data).status_code == 422


def test_income_edit_delete_updates_balance(client: TestClient) -> None:
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Teste",
            "kind": "cash",
            "opening_balance_minor": 0,
            "opening_balance_date": "2020-01-01",
        },
    ).json()
    income = {
        "kind": "income",
        "description": "Receita sintética",
        "amount_minor": 10001,
        "account_id": account["id"],
        "payment_method": "pix",
        "transaction_date": "2025-01-01",
        "settlement_date": "2025-01-01",
        "status": "settled",
    }
    created = client.post("/api/v1/transactions", json=income)
    assert created.status_code == 201
    assert client.get("/api/v1/accounts").json()[0]["balance_minor"] == "10001"
    transaction_id = created.json()["id"]
    assert (
        client.put(
            f"/api/v1/transactions/{transaction_id}",
            json={**income, "amount_minor": 25001},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/accounts").json()[0]["balance_minor"] == "25001"
    assert client.delete(f"/api/v1/transactions/{transaction_id}").status_code == 204
    assert client.get("/api/v1/accounts").json()[0]["balance_minor"] == "0"
