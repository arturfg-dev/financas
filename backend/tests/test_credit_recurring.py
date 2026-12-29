from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from owner_fixture import prepare_owner

from finance_app.credit.service import cycle_dates, split_amount


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("FINANCE_DB_PATH", str(tmp_path / "phase4.db"))
    return prepare_owner()


def test_cycle_and_rounding() -> None:
    assert split_amount(10000, 3) == [3334, 3333, 3333]
    assert split_amount(1, 1) == [1]
    assert sum(split_amount(9_007_199_254_740_991, 120)) == 9_007_199_254_740_991
    assert cycle_dates(date(2024, 2, 1), 30, 31) == (
        date(2024, 2, 29),
        date(2024, 3, 31),
    )
    assert cycle_dates(date(2024, 3, 1), 30, 31) == (
        date(2024, 3, 30),
        date(2024, 3, 31),
    )
    assert cycle_dates(date(2024, 12, 1), 31, 5) == (
        date(2024, 12, 31),
        date(2025, 1, 5),
    )
    assert cycle_dates(date(2025, 1, 1), 5, 5) == (date(2025, 1, 5), date(2025, 2, 5))


def test_credit_cycles_persist_and_payments_affect_cash_once(
    client: TestClient,
) -> None:
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Conta sintética",
            "kind": "checking",
            "opening_balance_minor": 20000,
            "opening_balance_date": "2020-01-01",
        },
    ).json()
    card_data = {"name": "Cartão sintético", "closing_day": 30, "due_day": 31}
    card = client.post("/api/v1/credit/cards", json=card_data).json()
    purchase = {
        "description": "Compra parcelada",
        "card_id": card["id"],
        "purchase_date": "2024-02-28",
        "amount_minor": 10000,
        "installment_count": 3,
    }
    assert client.post("/api/v1/credit/purchases", json=purchase).status_code == 201
    assert (
        client.post(
            "/api/v1/credit/purchases",
            json={
                **purchase,
                "description": "Compra no fechamento",
                "purchase_date": "2024-02-29",
                "amount_minor": 100,
                "installment_count": 1,
            },
        ).status_code
        == 201
    )
    endpoint = "/api/v1/credit/invoices"
    invoices = client.get(endpoint).json()
    assert [
        (i["cycle"], i["closing_date"], i["due_date"], i["amount_minor"])
        for i in invoices
    ] == [
        ("2024-02-01", "2024-02-29", "2024-03-31", "3334"),
        ("2024-03-01", "2024-03-30", "2024-03-31", "3433"),
        ("2024-04-01", "2024-04-30", "2024-05-31", "3333"),
    ]
    route = f"/api/v1/credit/cards/{card['id']}"
    assert (
        client.put(
            route, json={**card_data, "closing_day": 10, "due_day": 20}
        ).status_code
        == 200
    )
    assert client.get(endpoint).json() == invoices
    assert (
        client.post(
            "/api/v1/credit/purchases",
            json={
                **purchase,
                "description": "Compra corrigível",
                "purchase_date": "2024-02-15",
                "amount_minor": 1,
                "installment_count": 1,
            },
        ).status_code
        == 201
    )
    first, second, _ = client.get(endpoint).json()
    assert first["amount_minor"] == "3335"  # Persisted February close still applies.
    assert client.get("/api/v1/accounts").json()[0]["balance_minor"] == "20000"

    path = f"{endpoint}/{first['id']}/payments"
    payment = {
        "account_id": account["id"],
        "paid_date": "2024-02-29",
        "amount_minor": 1000,
    }
    assert (
        client.post(path, json={**payment, "paid_date": "2024-02-01"}).status_code
        == 422
    )
    partial = client.post(path, json=payment)
    assert partial.status_code == 201, partial.text
    assert partial.json()["outstanding_minor"] == "2335"
    assert partial.json()["items"][0]["paid_minor"] == "1000"
    paid_item = first["items"][0]["id"]
    assert (
        client.post(
            f"/api/v1/credit/installments/{paid_item}/preview",
            json={
                "action": "move",
                "cycle": "2024-03-01",
            },
        ).status_code
        == 409
    )

    movable = first["items"][1]["id"]
    correction = {"action": "move", "cycle": second["cycle"]}
    preview_url = f"/api/v1/credit/installments/{movable}"
    impact = client.post(f"{preview_url}/preview", json=correction).json()
    assert impact["old_remaining_minor"] == "2334"
    assert impact["new_remaining_minor"] == "3434"
    assert client.get(endpoint).json()[0]["outstanding_minor"] == "2335"
    assert (
        client.post(
            f"{preview_url}/change",
            json={
                **correction,
                "confirmed_impact": {**impact, "old_remaining_minor": "0"},
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{preview_url}/change",
            json={
                **correction,
                "confirmed_impact": impact,
            },
        ).status_code
        == 200
    )

    barrier = Barrier(2)

    def concurrent_payment() -> int:
        barrier.wait(timeout=5)
        return client.post(
            path, json={**payment, "amount_minor": 2334, "paid_date": "2024-03-01"}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(concurrent_payment) for _ in range(2)]
        assert sorted(future.result(timeout=10) for future in futures) == [201, 422]

    assert client.get(endpoint).json()[0]["status"] == "paid"
    assert client.get("/api/v1/accounts").json()[0]["balance_minor"] == "16666"
    feb = client.get("/api/v1/dashboard?year=2024&month=2").json()["current"]
    march = client.get("/api/v1/dashboard?year=2024&month=3").json()["current"]
    annual = client.get("/api/v1/dashboard?year=2024").json()["current"]
    assert feb["expense"]["amount_minor"] == "0"
    assert feb["cash_flow"]["amount_minor"] == "-1000"
    assert march["expense"]["amount_minor"] == "6768"
    assert march["cash_expense"]["amount_minor"] == "0"
    assert march["cash_invoice_payment"]["amount_minor"] == "2334"
    assert march["methods"][0]["label"] == "Crédito"
    assert annual["expense"]["amount_minor"] == "10101"
    assert annual["months"][2]["expense"]["amount_minor"] == "6768"
    assert annual["months"][4]["expense"]["amount_minor"] == "3333"
    assert client.get("/api/v1/transactions").json()["items"] == []


def test_recurrence_forecast_anchor_and_idempotent_confirmation(
    client: TestClient,
) -> None:
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Benefícios sintéticos",
            "kind": "wallet",
            "is_restricted": True,
            "opening_balance_minor": None,
            "opening_balance_date": "2020-01-01",
        },
    ).json()
    assert account["is_restricted"] is True
    data = {
        "description": "Assinatura sintética",
        "kind": "expense",
        "amount_minor": 1001,
        "account_id": account["id"],
        "payment_method": "pix",
        "start_date": "2024-01-31",
        "subscription": True,
        "variable": True,
    }
    result = client.post("/api/v1/recurring", json=data)
    assert result.status_code == 201, result.text
    rule = result.json()
    assert rule["monthly_estimate_minor"] == "1001"
    assert rule["annual_estimate_minor"] == "12012"
    forecast = "/api/v1/recurring/forecast?start=2024-01-01&end=2024-03-31"
    assert [item["scheduled_date"] for item in client.get(forecast).json()] == [
        "2024-01-31",
        "2024-02-29",
        "2024-03-31",
    ]
    path = f"/api/v1/recurring/{rule['id']}/occurrences"
    payload = {"amount_minor": 1002, "settlement_date": "2024-03-01"}
    barrier = Barrier(2)

    def simultaneous_confirmation() -> dict:
        barrier.wait(timeout=5)
        response = client.post(f"{path}/2024-02-29/confirm", json=payload)
        assert response.status_code == 200
        return response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(simultaneous_confirmation) for _ in range(2)]
        first, second = [future.result(timeout=10) for future in futures]
    assert first == second
    transaction_id = first["transaction_id"]
    assert len(client.get("/api/v1/transactions").json()["items"]) == 1
    period = client.get("/api/v1/dashboard?year=2024&month=2").json()["current"]
    assert period["expense"]["amount_minor"] == "1002"
    assert period["recurring_forecasts"] == []
    skipped = client.post(f"{path}/2024-03-31/skip").json()
    assert skipped["state"] == "skipped"
    assert client.delete(f"/api/v1/transactions/{transaction_id}").status_code == 204
    retry = client.post(f"{path}/2024-02-29/confirm", json=payload).json()
    assert retry["state"] == "cancelled"
    assert retry["transaction_id"] is None
    assert [item["scheduled_date"] for item in client.get(forecast).json()] == [
        "2024-01-31"
    ]


def test_custom_recurring_income_and_salary_anchor(client: TestClient) -> None:
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Conta sintética",
            "kind": "cash",
            "opening_balance_minor": None,
            "opening_balance_date": "2020-01-01",
        },
    ).json()
    data = {
        "description": "Receita sintética",
        "kind": "income",
        "account_id": account["id"],
        "payment_method": "pix",
        "start_date": "2025-02-01",
        "main_income": True,
        "monthly_day": 31,
    }
    assert client.post("/api/v1/recurring", json=data).status_code == 201
    assert client.post("/api/v1/recurring", json=data).status_code == 409
    assert (
        client.post(
            "/api/v1/recurring",
            json={
                **data,
                "main_income": False,
                "monthly_day": None,
                "frequency": "custom",
                "interval_days": 20,
            },
        ).status_code
        == 201
    )
    forecasts = client.get(
        "/api/v1/recurring/forecast?start=2025-02-01&end=2025-03-15"
    ).json()
    assert [item["scheduled_date"] for item in forecasts] == [
        "2025-02-01",
        "2025-02-21",
        "2025-02-28",
        "2025-03-13",
    ]
    assert all(item["amount_minor"] is None for item in forecasts)


def test_cancel_future_installment_preserves_original_plan_and_paid_item(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("finance_app.credit.routes.today", lambda: date(2025, 1, 15))
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Conta sintética",
            "kind": "cash",
            "opening_balance_minor": 10000,
            "opening_balance_date": "2025-01-01",
        },
    ).json()
    card = client.post(
        "/api/v1/credit/cards",
        json={
            "name": "Cartão sintético",
            "closing_day": 28,
            "due_day": 5,
        },
    ).json()
    assert (
        client.post(
            "/api/v1/credit/purchases",
            json={
                "description": "Plano sintético",
                "card_id": card["id"],
                "amount_minor": 2001,
                "installment_count": 2,
                "purchase_date": "2025-01-02",
            },
        ).status_code
        == 201
    )
    endpoint = "/api/v1/credit/invoices"
    first, second = client.get(endpoint).json()
    assert (
        client.post(
            f"{endpoint}/{first['id']}/payments",
            json={
                "account_id": account["id"],
                "paid_date": "2025-01-15",
                "amount_minor": 1001,
            },
        ).status_code
        == 201
    )
    route = f"/api/v1/credit/installments/{second['items'][0]['id']}"
    change = {"action": "cancel"}
    impact = client.post(f"{route}/preview", json=change).json()
    assert impact["old_remaining_minor"] == "0"
    assert (
        client.post(
            f"{route}/change", json={**change, "confirmed_impact": impact}
        ).status_code
        == 200
    )
    current_first, current_second = client.get(endpoint).json()
    assert current_first["status"] == "paid"
    assert current_second["status"] == "empty"
    assert current_second["items"][0]["cancelled"] is True
    assert current_first["items"][0]["plan_total_minor"] == 2001
    assert current_second["items"][0]["plan_total_minor"] == 2001
    report = client.get("/api/v1/dashboard?year=2025").json()["current"]
    assert report["expense"]["amount_minor"] == "1001"
    assert report["cash_flow"]["amount_minor"] == "-1001"
    assert report["upcoming_invoices"] == []


def test_recurring_card_charge_creates_one_purchase_without_cash(
    client: TestClient,
) -> None:
    card = client.post(
        "/api/v1/credit/cards",
        json={
            "name": "Cartão sintético",
            "closing_day": 10,
            "due_day": 15,
        },
    ).json()
    response = client.post(
        "/api/v1/recurring",
        json={
            "description": "Assinatura no crédito",
            "kind": "expense",
            "amount_minor": 1001,
            "card_id": card["id"],
            "payment_method": "credit",
            "start_date": "2025-01-10",
            "subscription": True,
        },
    )
    assert response.status_code == 201, response.text
    rule = response.json()
    path = f"/api/v1/recurring/{rule['id']}/occurrences/2025-01-10/confirm"
    values = {"amount_minor": 1201, "purchase_date": "2025-01-10"}
    first = client.post(path, json=values)
    assert first.status_code == 200, first.text
    assert first.json()["plan_id"] is not None
    assert first.json()["transaction_id"] is None
    assert client.post(path, json=values).json() == first.json()
    assert (
        client.get("/api/v1/dashboard?year=2025&month=1").json()["current"][
            "recurring_forecasts"
        ]
        == []
    )
    february = client.get("/api/v1/dashboard?year=2025&month=2").json()["current"]
    assert february["expense"]["amount_minor"] == "1201"
    assert february["cash_flow"]["amount_minor"] == "0"
    assert february["upcoming_invoices"][0]["outstanding_minor"] == "1201"


def test_preview_is_bound_to_closing_cycle_even_with_equal_due_and_balance(
    client: TestClient,
) -> None:
    card = client.post(
        "/api/v1/credit/cards",
        json={
            "name": "Cartão de teste",
            "closing_day": 30,
            "due_day": 31,
        },
    ).json()
    assert (
        client.post(
            "/api/v1/credit/purchases",
            json={
                "card_id": card["id"],
                "description": "Compra sintética",
                "amount_minor": 500,
                "purchase_date": "2024-01-02",
            },
        ).status_code
        == 201
    )
    original = client.get("/api/v1/credit/invoices").json()
    item = original[0]["items"][0]
    route = f"/api/v1/credit/installments/{item['id']}"
    february = {"action": "move", "cycle": "2024-02-01"}
    march = {"action": "move", "cycle": "2024-03-01"}
    preview = client.post(f"{route}/preview", json=february).json()
    other = client.post(f"{route}/preview", json=march).json()
    assert preview["new_due_date"] == other["new_due_date"] == "2024-03-31"
    assert preview["new_remaining_minor"] == other["new_remaining_minor"] == "500"
    conflict = client.post(
        f"{route}/change", json={**march, "confirmed_impact": preview}
    )
    assert conflict.status_code == 409
    assert client.get("/api/v1/credit/invoices").json() == original
    applied = client.post(
        f"{route}/change", json={**february, "confirmed_impact": preview}
    )
    assert applied.status_code == 200
    assert applied.json()["old_cycle"] == "2024-01-01"
    assert applied.json()["new_cycle"] == "2024-02-01"
    assert client.get("/api/v1/credit/invoices").json()[1]["cycle"] == "2024-02-01"


def test_split_amount_matches_every_cent_at_all_supported_counts() -> None:
    for count in range(1, 121):
        for total in (count, count + 1, 10000, 9_007_199_254_740_991):
            parts = split_amount(total, count)
            assert len(parts) == count
            assert sum(parts) == total
            assert all(type(part) is int and part > 0 for part in parts)
            assert parts == sorted(parts, reverse=True)
            assert max(parts) - min(parts) <= 1
