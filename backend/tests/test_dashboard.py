from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from owner_fixture import prepare_owner


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("FINANCE_DB_PATH", str(tmp_path / "dashboard.db"))
    return prepare_owner()


def test_dashboard_competence_cash_categories_and_drilldown(client: TestClient) -> None:
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Conta teste",
            "kind": "cash",
            "opening_balance_minor": 0,
            "opening_balance_date": "2020-01-01",
        },
    ).json()["id"]
    other = client.post(
        "/api/v1/accounts",
        json={
            "name": "Conta B",
            "kind": "cash",
            "opening_balance_minor": 0,
            "opening_balance_date": "2020-01-01",
        },
    ).json()["id"]
    category = next(
        c for c in client.get("/api/v1/categories").json() if c["kind"] == "expense"
    )
    base = {
        "description": "Exemplo",
        "account_id": account,
        "payment_method": "pix",
        "transaction_date": "2025-02-01",
        "settlement_date": "2025-03-01",
        "status": "settled",
    }

    def add(**values: object) -> int:
        result = client.post("/api/v1/transactions", json={**base, **values})
        assert result.status_code == 201, result.text
        return result.json()["id"]

    income = add(kind="income", amount_minor=10001)
    expense = add(kind="expense", amount_minor=3334, category_id=category["id"])
    no_category = add(kind="expense", amount_minor=3333, payment_method="debit")
    contribution = add(kind="investment_contribution", amount_minor=500)
    withdrawal = add(kind="investment_withdrawal", amount_minor=100)
    add(kind="transfer", amount_minor=9999, destination_account_id=other)
    add(kind="expense", amount_minor=8000, status="cancelled", settlement_date=None)
    pending = add(
        kind="expense",
        amount_minor=3000,
        status="pending",
        settlement_date=None,
        due_date="2025-02-22",
    )
    january = add(
        kind="income",
        amount_minor=1000,
        transaction_date="2025-01-01",
        settlement_date="2025-01-01",
    )
    data = client.get("/api/v1/dashboard", params={"year": 2025, "month": 2}).json()
    current = data["current"]
    assert current["income"]["amount_minor"] == "10001"
    assert current["expense"]["amount_minor"] == "6667"
    assert current["net_investment"]["amount_minor"] == "400"
    assert current["operational_result"]["amount_minor"] == "3334"
    assert current["result_after_investment"]["amount_minor"] == "2934"
    assert current["cash_flow"]["amount_minor"] == "0"
    assert set(current["result_after_investment"]["transaction_ids"]) == {
        income,
        expense,
        no_category,
        contribution,
        withdrawal,
    }
    assert current["upcoming_ids"] == [pending]
    assert data["previous"]["income"]["transaction_ids"] == [january]
    assert {bucket["label"] for bucket in current["categories"]} == {
        category["name"],
        "Sem categoria",
    }
    assert (
        sum(int(bucket["metric"]["amount_minor"]) for bucket in current["methods"])
        == 6667
    )
    assert {item["id"] for item in data["transactions"]}.issuperset(
        {income, expense, no_category, pending, january}
    )
    march = client.get("/api/v1/dashboard", params={"year": 2025, "month": 3}).json()[
        "current"
    ]
    assert march["cash_flow"]["amount_minor"] == "2934"
    assert march["income"]["amount_minor"] == "0"
    assert set(march["cash_flow"]["transaction_ids"]) == {
        income,
        expense,
        no_category,
        contribution,
        withdrawal,
    }
    annual = client.get("/api/v1/dashboard", params={"year": 2025}).json()
    assert annual["current"]["income"]["amount_minor"] == "11001"
    assert annual["current"]["months"][1]["expense"]["amount_minor"] == "6667"
    assert annual["previous"] is None
    assert (
        client.get("/api/v1/dashboard", params={"year": 2025, "month": 13}).status_code
        == 422
    )


def test_empty_dashboard_keeps_all_months_and_no_consumption(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/dashboard", params={"year": 2024})
    assert response.status_code == 200
    report = response.json()
    period = report["current"]
    zero = {"amount_minor": "0", "transaction_ids": []}
    assert period["has_data"] is False
    assert period["income"] == period["expense"] == period["cash_flow"] == zero
    assert period["categories"] == period["methods"] == period["upcoming_ids"] == []
    assert [month["month"] for month in period["months"]] == list(range(1, 13))
    assert all(
        month["income"] == month["expense"] == zero for month in period["months"]
    )
    assert report["previous"] is None
    assert report["transactions"] == []


def test_dashboard_preserves_centavos_and_period_boundaries(client: TestClient) -> None:
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Conta teste",
            "kind": "cash",
            "opening_balance_minor": None,
            "opening_balance_date": "2020-01-01",
        },
    )
    assert account.status_code == 201

    def expense(amount: int, day: str, method: str) -> int:
        response = client.post(
            "/api/v1/transactions",
            json={
                "kind": "expense",
                "description": "Despesa sintética",
                "account_id": account.json()["id"],
                "payment_method": method,
                "transaction_date": day,
                "settlement_date": day,
                "amount_minor": amount,
                "status": "settled",
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    maximum = 9_007_199_254_740_991
    prior_year = expense(1, "2023-12-31", "cash")
    january = expense(maximum, "2024-01-31", "pix")
    leap_day = expense(maximum, "2024-02-29", "pix")
    one_cent = expense(1, "2024-02-29", "debit")
    next_month = expense(2, "2024-03-01", "boleto")

    response = client.get("/api/v1/dashboard", params={"year": 2024, "month": 2})
    assert response.status_code == 200
    report = response.json()
    period = report["current"]
    assert period["end"] == "2024-02-29"
    assert period["expense"]["amount_minor"] == "9007199254740992"
    assert period["cash_flow"]["amount_minor"] == "-9007199254740992"
    assert period["categories"][0]["percent"] == "100.00"
    assert [
        (bucket["key"], bucket["percent"], bucket["metric"]["transaction_ids"])
        for bucket in period["methods"]
    ] == [("pix", "100.00", [leap_day]), ("debit", "0.00", [one_cent])]
    assert period["methods"][1]["plot_value"] == 1
    assert report["previous"]["expense"]["transaction_ids"] == [january]

    response = client.get("/api/v1/dashboard", params={"year": 2024, "month": 1})
    assert response.json()["previous"]["expense"]["transaction_ids"] == [prior_year]

    response = client.get("/api/v1/dashboard", params={"year": 2024})
    assert response.status_code == 200
    report = response.json()
    period = report["current"]
    assert period["operational_result"]["amount_minor"] == "-18014398509481985"
    assert period["months"][1]["expense"]["transaction_ids"] == [one_cent, leap_day]
    assert period["months"][2]["expense"]["transaction_ids"] == [next_month]
    assert report["previous"]["expense"]["transaction_ids"] == [prior_year]


def test_december_january_cash_competence_and_annual_filters_reconcile(
    client: TestClient,
) -> None:
    api = "/api/v1"

    def create(path: str, body: dict) -> dict:
        response = client.post(f"{api}/{path}", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    checking, destination = [
        create(
            "accounts",
            {
                "kind": "cash",
                "name": name,
                "opening_balance_date": "2023-01-01",
                "opening_balance_minor": 50000,
            },
        )["id"]
        for name in ("Conta de teste", "Carteira de teste")
    ]
    common = {
        "description": "Movimento sintético",
        "account_id": checking,
        "payment_method": "pix",
        "status": "settled",
        "settlement_date": "2024-01-02",
        "transaction_date": "2023-12-31",
    }
    for kind, amount in (
        ("income", 10000),
        ("expense", 500),
        ("investment_contribution", 300),
        ("investment_withdrawal", 200),
    ):
        create("transactions", {**common, "kind": kind, "amount_minor": amount})
    create(
        "transactions",
        {
            **common,
            "kind": "transfer",
            "amount_minor": 90_000,
            "destination_account_id": destination,
        },
    )
    for status in ("planned", "pending", "cancelled"):
        create(
            "transactions",
            {
                **common,
                "kind": "expense",
                "amount_minor": 80000,
                "status": status,
                "settlement_date": None,
            },
        )
    card = create(
        "credit/cards", {"name": "Cartão sintético", "closing_day": 31, "due_day": 5}
    )
    create(
        "credit/purchases",
        {
            "card_id": card["id"],
            "description": "Plano sintético",
            "purchase_date": "2023-12-30",
            "amount_minor": 10_000,
            "installment_count": 3,
        },
    )
    invoice = client.get(f"{api}/credit/invoices").json()[0]
    for paid_date, amount in (("2023-12-31", 1500), ("2024-01-05", 1834)):
        create(
            f"credit/invoices/{invoice['id']}/payments",
            {
                "account_id": checking,
                "amount_minor": amount,
                "paid_date": paid_date,
            },
        )

    def dashboard(year: int, month: int | None = None) -> dict:
        params = {"year": year}
        if month:
            params["month"] = month
        response = client.get(f"{api}/dashboard", params=params)
        assert response.status_code == 200
        return response.json()["current"]

    december = dashboard(2023, 12)
    january = dashboard(2024, 1)
    assert december["expense"]["amount_minor"] == "500"
    assert december["operational_result"]["amount_minor"] == "9500"
    assert december["result_after_investment"]["amount_minor"] == "9400"
    assert december["cash_flow"]["amount_minor"] == "-1500"
    assert january["expense"]["amount_minor"] == "3334"
    assert january["cash_flow"]["amount_minor"] == "7566"
    assert january["cash_invoice_payment"]["amount_minor"] == "1834"
    assert january["cash_expense"]["amount_minor"] == "500"
    assert january["upcoming_invoices"] == []
    for year in (2023, 2024):
        annual = dashboard(year)
        months = [dashboard(year, month) for month in range(1, 13)]
        for key in (
            "income",
            "expense",
            "operational_result",
            "result_after_investment",
            "investment_contribution",
            "investment_withdrawal",
            "net_investment",
            "cash_invoice_payment",
            "cash_flow",
        ):
            assert sum(int(month[key]["amount_minor"]) for month in months) == int(
                annual[key]["amount_minor"]
            )
        for month, row in zip(months, annual["months"], strict=True):
            assert row["expense"] == month["expense"]
            assert row["income"] == month["income"]
            for breakdown in ("categories", "methods"):
                assert sum(
                    int(entry["metric"]["amount_minor"]) for entry in month[breakdown]
                ) == int(month["expense"]["amount_minor"])
