from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from owner_fixture import prepare_owner

API = "/api/v1"
PLANNING = f"{API}/planning"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("FINANCE_DB_PATH", str(tmp_path / "planning.db"))
    monkeypatch.setattr("finance_app.planning.routes.today", lambda: date(2024, 2, 10))
    return prepare_owner()


def account(
    client: TestClient, amount: int | None = 100_000, restricted: bool = False
) -> int:
    response = client.post(
        f"{API}/accounts",
        json={
            "name": "Conta sintética",
            "kind": "cash",
            "opening_balance_minor": amount,
            "opening_balance_date": "2024-01-01",
            "is_restricted": restricted,
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def post(client: TestClient, path: str, values: dict) -> dict:
    response = client.post(f"{API}{path}", json=values)
    assert response.is_success, response.text
    return response.json()


def test_projection_uses_balances_partial_invoices_overdue_and_salary(
    client: TestClient,
) -> None:
    main = account(client)
    restricted = account(client, 50000, True)
    settings = client.get(f"{API}/settings").json()
    assert (
        client.put(
            f"{API}/settings",
            json={
                **settings,
                "income_day_mode": "fixed",
                "main_income_day": 31,
                "main_income_amount_minor": 10000,
            },
        ).status_code
        == 200
    )
    common = {
        "kind": "expense",
        "account_id": main,
        "payment_method": "pix",
        "description": "Fluxo sintético",
    }
    for amount, day in ((2000, "2024-01-08"), (1000, "2024-02-01")):
        post(
            client,
            "/transactions",
            {
                **common,
                "amount_minor": amount,
                "transaction_date": day,
                "settlement_date": day,
                "status": "settled",
            },
        )
    overdue = post(
        client,
        "/transactions",
        {
            **common,
            "description": "Pendente sintética",
            "amount_minor": 900,
            "status": "pending",
            "transaction_date": "2024-01-15",
            "due_date": "2024-02-01",
        },
    )
    for amount, status, day, account_id in (
        (2500, "planned", "2024-02-15", main),
        (8888, "cancelled", "2024-02-13", main),
        (500, "pending", "2024-02-20", restricted),
    ):
        post(
            client,
            "/transactions",
            {
                **common,
                "amount_minor": amount,
                "status": status,
                "transaction_date": day,
                "account_id": account_id,
            },
        )
    card = post(
        client,
        "/credit/cards",
        {"name": "Cartão sintético", "closing_day": 10, "due_day": 15},
    )
    post(
        client,
        "/credit/purchases",
        {
            "description": "Despesa no cartão",
            "amount_minor": 4000,
            "purchase_date": "2024-01-03",
            "card_id": card["id"],
        },
    )
    invoice = client.get(f"{API}/credit/invoices").json()[0]
    post(
        client,
        f"/credit/invoices/{invoice['id']}/payments",
        {
            "amount_minor": 1000,
            "account_id": main,
            "paid_date": "2024-01-08",
        },
    )
    post(
        client,
        "/recurring",
        {
            "description": "Recorrência sintética",
            "kind": "expense",
            "amount_minor": 700,
            "account_id": main,
            "start_date": "2024-02-15",
            "payment_method": "pix",
        },
    )
    result = client.get(
        f"{PLANNING}/projection?horizon_months=3&alert_threshold_minor=99000"
    )
    assert result.status_code == 200, result.text
    projection = result.json()
    assert projection["opening_minor"] == "96000"
    assert projection["realized_outflows_minor"] == "1000"
    assert projection["months"][0]["base_balance_minor"] == "98900"
    assert projection["months"][0]["base_alert"] == "below_threshold"
    overdue_lines = [row for row in projection["lines"] if row["overdue"]]
    assert [
        (row["amount_minor"], row["projected_date"], row["original_date"])
        for row in overdue_lines
    ] == [
        ("3000", "2024-02-10", "2024-01-15"),
        ("900", "2024-02-10", "2024-02-01"),
    ]
    assert [
        row["projected_date"]
        for row in projection["lines"]
        if row["source"] == "main_income"
    ] == [
        "2024-02-29",
        "2024-03-31",
        "2024-04-30",
    ]
    assert [
        row["amount_minor"] for row in projection["lines"] if row["restricted"]
    ] == ["500"]
    assert (
        next(
            item
            for item in client.get(f"{API}/transactions").json()["items"]
            if item["id"] == overdue["id"]
        )
        == overdue
    )
    assert [
        invoice["outstanding_minor"]
        for invoice in client.get(f"{API}/credit/invoices").json()
    ] == ["3000"]
    assert client.get(f"{PLANNING}/projection?horizon_months=2").status_code == 422


def test_both_scenarios_use_same_base_and_simulate_without_writes(
    client: TestClient,
) -> None:
    main = account(client)
    account(client, None)
    card = post(
        client,
        "/credit/cards",
        {"name": "Cartão sintético", "closing_day": 31, "due_day": 5},
    )
    hypothesis = {
        "description": "Compra sintética",
        "amount_minor": 14000,
        "purchase_date": "2024-02-10",
        "installment_count": 3,
        "down_payment_minor": 4000,
        "first_due_date": "2024-02-29",
        "account_id": main,
    }
    compared = post(
        client,
        "/planning/scenarios",
        {
            "name": "Outro cenário",
            "horizon_months": 12,
            "description": "Compra no crédito",
            "amount_minor": 10000,
            "purchase_date": "2024-02-29",
            "installment_count": 3,
            "card_id": card["id"],
        },
    )
    snapshot = {
        key: client.get(f"{API}/{key}").json()
        for key in ("accounts", "credit/invoices", "transactions", "planning/scenarios")
    }
    simulation = post(
        client,
        "/planning/simulate",
        {
            "horizon_months": 6,
            "purchase": hypothesis,
            "comparison_id": compared["id"],
        },
    )
    assert len(simulation["months"]) == 6
    assert simulation["complete"] is False
    assert "Saldo inicial desconhecido" in simulation["gaps"][0]
    assert [row["base_balance_minor"] for row in simulation["months"]] == ["100000"] * 6
    assert [row["base_balance_minor"] for row in simulation["alternative_months"]] == [
        "100000"
    ] * 6
    assert [row["difference_minor"] for row in simulation["months"][:3]] == [
        "-7334",
        "-10667",
        "-14000",
    ]
    assert [
        (part["due_date"], part["amount_minor"])
        for part in simulation["purchase"]["schedule"]
    ] == [
        ("2024-02-10", 4000),
        ("2024-02-29", 3334),
        ("2024-03-29", 3333),
        ("2024-04-29", 3333),
    ]
    assert [part["due_date"] for part in simulation["alternative"]["schedule"]] == [
        "2024-04-05",
        "2024-05-05",
        "2024-06-05",
    ]
    assert simulation["alternative"]["convertible"] is False
    assert snapshot == {key: client.get(f"{API}/{key}").json() for key in snapshot}

    last_day = post(
        client,
        "/planning/simulate",
        {
            "horizon_months": 12,
            "purchase": {
                **hypothesis,
                "first_due_date": "2024-01-31",
                "purchase_date": "2024-01-31",
            },
        },
    )
    assert [part["due_date"] for part in last_day["purchase"]["schedule"][1:]] == [
        "2024-01-31",
        "2024-02-29",
        "2024-03-31",
    ]
    assert len(last_day["months"]) == 12


def test_recurring_income_confirmation_replaces_forecast_and_unknowns_are_visible(
    client: TestClient,
) -> None:
    main = account(client, None)
    settings = client.get(f"{API}/settings").json()
    assert (
        client.put(
            f"{API}/settings",
            json={
                **settings,
                "income_day_mode": "fixed",
                "main_income_day": 10,
                "main_income_amount_minor": 99999,
            },
        ).status_code
        == 200
    )
    income = post(
        client,
        "/recurring",
        {
            "description": "Renda real sintética",
            "kind": "income",
            "main_income": True,
            "amount_minor": 10000,
            "account_id": main,
            "payment_method": "pix",
            "start_date": "2024-02-10",
        },
    )
    post(
        client,
        f"/recurring/{income['id']}/occurrences/2024-02-10/confirm",
        {
            "amount_minor": 10000,
            "settlement_date": "2024-02-10",
        },
    )
    post(
        client,
        "/recurring",
        {
            "description": "Conta de valor desconhecido",
            "kind": "expense",
            "amount_minor": None,
            "account_id": main,
            "payment_method": "pix",
            "start_date": "2024-02-10",
        },
    )
    projection = client.get(f"{PLANNING}/projection").json()
    assert projection["opening_minor"] is None
    assert projection["realized_inflows_minor"] == "10000"
    assert projection["months"][0]["base_balance_minor"] is None
    assert projection["months"][0]["inflows_minor"] == "0"
    assert projection["months"][1]["inflows_minor"] == "10000"
    assert any("Valor previsto desconhecido" in item for item in projection["gaps"])


def test_conversion_requires_confirmation_and_is_atomic_on_retry(
    client: TestClient,
) -> None:
    main = account(client)
    card = post(
        client,
        "/credit/cards",
        {"name": "Cartão sintético", "closing_day": 10, "due_day": 15},
    )
    saved = post(
        client,
        "/planning/scenarios",
        {
            "name": "Teste",
            "description": "Compra sintética",
            "horizon_months": 3,
            "purchase_date": "2024-02-10",
            "card_id": card["id"],
            "account_id": main,
            "amount_minor": 14000,
            "installment_count": 3,
            "down_payment_minor": 4000,
        },
    )
    route = f"{PLANNING}/scenarios/{saved['id']}"
    assert (
        client.put(route, json={"name": "Compra revisada"}).json()["name"]
        == "Compra revisada"
    )
    schedule = client.get(f"{route}/projection").json()["purchase"]["schedule"]
    assert (
        client.post(
            f"{route}/convert", json={"confirmed": False, "schedule": schedule}
        ).status_code
        == 422
    )
    card_edit = {"name": "Editado", "closing_day": 11, "due_day": 16}
    assert (
        client.put(f"{API}/credit/cards/{card['id']}", json=card_edit).status_code
        == 200
    )
    assert (
        client.post(
            f"{route}/convert", json={"confirmed": True, "schedule": schedule}
        ).status_code
        == 409
    )
    assert client.get(f"{API}/transactions").json()["items"] == []
    assert client.get(f"{API}/credit/invoices").json() == []
    assert client.get(f"{API}/accounts").json()[0]["balance_minor"] == "100000"

    schedule = client.get(f"{route}/projection").json()["purchase"]["schedule"]
    gate = Barrier(2)

    def convert() -> dict:
        gate.wait(timeout=5)
        response = client.post(
            f"{route}/convert", json={"confirmed": True, "schedule": schedule}
        )
        assert response.status_code == 200, response.text
        return response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(convert) for _ in range(2)]
        first, second = [job.result(timeout=10) for job in jobs]
    assert first == second
    transactions = client.get(f"{API}/transactions").json()["items"]
    assert len(transactions) == 1
    assert transactions[0]["amount_minor"] == 4000
    assert transactions[0]["status"] == "pending"
    assert (
        sum(
            int(invoice["amount_minor"])
            for invoice in client.get(f"{API}/credit/invoices").json()
        )
        == 10000
    )
    assert client.get(f"{route}/projection").status_code == 409
    assert client.delete(route).status_code == 204
    assert client.get(f"{API}/transactions").json()["items"] == transactions


def test_future_cash_installments_can_be_registered_as_pending(
    client: TestClient,
) -> None:
    main = account(client, 1000)
    scenario = post(
        client,
        "/planning/scenarios",
        {
            "name": "Parcelas futuras",
            "description": "Compra sintética",
            "horizon_months": 3,
            "purchase_date": "2024-02-29",
            "first_due_date": "2024-03-31",
            "account_id": main,
            "amount_minor": 2001,
            "installment_count": 2,
        },
    )
    route = f"{PLANNING}/scenarios/{scenario['id']}"
    initial = client.get(f"{route}/projection").json()
    assert initial["purchase"]["convertible"]
    assert initial["months"][0]["difference_minor"] == "0"
    assert initial["months"][1]["purchase_alert"] == "negative"
    assert initial["months"][2]["difference_minor"] == "-2001"
    assert (
        client.post(
            f"{route}/convert",
            json={
                "confirmed": True,
                "schedule": initial["purchase"]["schedule"],
            },
        ).status_code
        == 200
    )
    result = client.get(f"{API}/transactions").json()["items"]
    assert [
        (item["amount_minor"], item["due_date"], item["status"]) for item in result
    ] == [
        (1000, "2024-04-30", "pending"),
        (1001, "2024-03-31", "pending"),
    ]
    assert client.get(f"{API}/accounts").json()[0]["balance_minor"] == "1000"
    current = client.get(f"{PLANNING}/projection").json()
    assert [row["base_balance_minor"] for row in current["months"]] == [
        "1000",
        "-1",
        "-1001",
    ]


def test_deleted_scenario_cannot_redirect_a_retry_to_another_purchase(
    client: TestClient,
) -> None:
    main = account(client)
    values = {
        "name": "Hipótese original",
        "description": "Compra original",
        "account_id": main,
        "amount_minor": 1000,
        "purchase_date": "2024-02-10",
        "horizon_months": 3,
    }
    original = post(client, "/planning/scenarios", values)
    route = f"{PLANNING}/scenarios/{original['id']}"
    schedule = client.get(f"{route}/projection").json()["purchase"]["schedule"]
    confirmation = {"confirmed": True, "schedule": schedule}
    assert client.post(f"{route}/convert", json=confirmation).status_code == 200
    assert client.delete(route).status_code == 204
    replacement = post(
        client,
        "/planning/scenarios",
        {
            **values,
            "name": "Segunda hipótese",
            "description": "Outra compra",
        },
    )
    retry = client.post(f"{route}/convert", json=confirmation)
    assert retry.status_code == 404
    assert replacement["id"] != original["id"]
    assert client.get(f"{PLANNING}/scenarios").json() == [replacement]
    records = client.get(f"{API}/transactions").json()["items"]
    assert [row["description"] for row in records] == ["Compra original"]


def test_deleted_entry_cannot_be_replaced_in_a_conversion_receipt(
    client: TestClient,
) -> None:
    main = account(client)
    scenario = post(
        client,
        "/planning/scenarios",
        {
            "name": "Compra confirmada",
            "description": "Compra sintética",
            "account_id": main,
            "amount_minor": 1000,
            "purchase_date": "2024-02-10",
            "horizon_months": 3,
        },
    )
    route = f"{PLANNING}/scenarios/{scenario['id']}"
    schedule = client.get(f"{route}/projection").json()["purchase"]["schedule"]
    receipt = client.post(
        f"{route}/convert", json={"confirmed": True, "schedule": schedule}
    ).json()
    old_id = receipt["converted_transaction_ids"][0]
    assert client.delete(f"{API}/transactions/{old_id}").status_code == 204
    body = {
        "description": "Lançamento posterior",
        "kind": "expense",
        "status": "pending",
        "amount_minor": 1000,
        "account_id": main,
        "payment_method": "pix",
        "transaction_date": "2024-02-10",
    }
    replacement = post(client, "/transactions", body)
    stale = client.put(
        f"{API}/transactions/{old_id}", json={**body, "amount_minor": 9999}
    )
    assert stale.status_code == 404
    assert replacement["id"] != old_id
    assert client.get(f"{API}/transactions").json()["items"] == [replacement]
    assert client.get(f"{PLANNING}/scenarios").json() == [receipt]


def test_only_explicit_boolean_and_integer_schedule_can_commit(
    client: TestClient,
) -> None:
    main = account(client)
    saved = post(
        client,
        "/planning/scenarios",
        {
            "name": "Confirmação",
            "description": "Compra sintética",
            "account_id": main,
            "amount_minor": 1,
            "purchase_date": "2024-02-10",
            "horizon_months": 3,
        },
    )
    route = f"{PLANNING}/scenarios/{saved['id']}"
    schedule = client.get(f"{route}/projection").json()["purchase"]["schedule"]
    for confirmed in (1, "true", False):
        assert (
            client.post(
                f"{route}/convert",
                json={
                    "confirmed": confirmed,
                    "schedule": schedule,
                },
            ).status_code
            == 422
        )
    for non_integer in (True, 1.0, "1"):
        assert (
            client.post(
                f"{route}/convert",
                json={
                    "confirmed": True,
                    "schedule": [{**schedule[0], "amount_minor": non_integer}],
                },
            ).status_code
            == 422
        )
    assert client.get(f"{API}/transactions").json()["items"] == []
    assert client.get(f"{API}/credit/invoices").json() == []
    assert client.get(f"{PLANNING}/scenarios").json() == [saved]
    assert (
        client.post(
            f"{route}/convert", json={"confirmed": True, "schedule": schedule}
        ).status_code
        == 200
    )
    assert len(client.get(f"{API}/transactions").json()["items"]) == 1
