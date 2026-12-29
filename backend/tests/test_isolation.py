"""Two genuine HTTP sessions, including an admin acting against a regular user."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from conftest import Installation, sign_in
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from finance_app.accounts import Account
from finance_app.database import engine_for
from finance_app.ownership import find_owned

API = "/api/v1/"
DAY = "2024-02-10"
SC = "planning/scenarios"
INV = "credit/invoices"


def seed(c, name):
    def create(route, payload):
        response = c.post(API + route, json=payload)
        assert response.status_code == 201, (route, response.text)
        return response.json()["id"]

    settings = c.get(API + "settings").json()
    settings.update(
        main_income_name=name,
        main_income_amount_minor=10000 if name.endswith("A") else 20000,
    )
    assert c.put(API + "settings", json=settings).status_code == 200
    account_data = {
        "name": name,
        "kind": "cash",
        "opening_balance_date": "2020-01-01",
        "opening_balance_minor": 123456,
    }
    account = create("accounts", account_data)
    category = create("categories", {"name": name, "kind": "expense"})
    entry = {
        "kind": "expense",
        "description": name,
        "amount_minor": 1234,
        "account_id": account,
        "category_id": category,
        "payment_method": "pix",
        "transaction_date": DAY,
        "status": "settled",
        "settlement_date": DAY,
    }
    transaction = create("transactions", entry)
    card_data = {"name": name, "closing_day": 20, "due_day": 28}
    card = create("credit/cards", card_data)
    purchase = {
        "card_id": card,
        "category_id": category,
        "description": name,
        "purchase_date": DAY,
        "amount_minor": 10000,
        "installment_count": 2,
    }
    create("credit/purchases", purchase)
    invoice, other = c.get(API + INV).json()
    payment = {"account_id": account, "paid_date": DAY, "amount_minor": 100}
    create(f"{INV}/{invoice['id']}/payments", payment)
    rule_data = {
        "kind": "expense",
        "description": name,
        "amount_minor": 800,
        "account_id": account,
        "category_id": category,
        "payment_method": "pix",
        "start_date": DAY,
        "subscription": True,
    }
    rule = create("recurring", rule_data)
    occurrence = f"recurring/{rule}/occurrences/{DAY}"
    confirmation = {"amount_minor": 800, "settlement_date": DAY}
    assert c.post(API + occurrence + "/confirm", json=confirmation).status_code == 200
    scenario_data = {
        "name": name,
        "description": name,
        "account_id": account,
        "amount_minor": 2301,
        "purchase_date": DAY,
        "horizon_months": 3,
    }
    scenario = create(SC, scenario_data)
    route = f"{SC}/{scenario}"
    schedule = c.get(API + route + "/projection").json()["purchase"]["schedule"]
    conversion = {"confirmed": True, "schedule": schedule}
    converted = create(SC, scenario_data)
    assert c.post(API + f"{SC}/{converted}/convert", json=conversion).status_code == 200
    item = other["items"][0]["id"]
    preview = f"credit/installments/{item}/preview"
    move = {"action": "move", "cycle": "2024-06-01"}
    impact = c.post(API + preview, json=move)
    assert impact.status_code == 200
    return {
        "account_data": account_data,
        "account": account,
        "category": category,
        "entry": entry,
        "transaction": transaction,
        "card_data": card_data,
        "card": card,
        "purchase": purchase,
        "invoice": invoice,
        "payment": payment,
        "rule_data": rule_data,
        "rule": rule,
        "occurrence": occurrence,
        "confirmation": confirmation,
        "scenario_data": scenario_data,
        "scenario": scenario,
        "route": route,
        "conversion": conversion,
        "converted": converted,
        "preview": preview,
        "move": move,
        "impact": impact,
    }


def snapshot(c):
    paths = [
        "accounts",
        "settings",
        "categories",
        "transactions",
        "credit/cards",
        INV,
        "recurring",
        "recurring/forecast?start=2024-01-01&end=2024-05-01",
        "dashboard?year=2024",
        "dashboard?year=2024&month=2",
        SC,
        "planning/projection?horizon_months=12",
        "exports/transactions",
    ]
    result = {}
    for path in paths:
        response = c.get(API + path)
        assert response.status_code == 200, path
        assert response.headers["cache-control"] == "no-store"
        result[path] = response.content
    return result


def attacks(c, own, foreign):
    def deny(method, path, data=None):
        response = c.request(method, API + path, json=data)
        assert response.status_code in (404, 422), (method, path, response.status_code)
        if not (path == "accounts" or path == "settings" or "user_id" in (data or {})):
            assert isinstance(response.json()["detail"], str), (method, path)
        return response.content

    for path, key, data in [
        ("accounts", "account", "account_data"),
        ("categories", "category", None),
        ("transactions", "transaction", "entry"),
        ("credit/cards", "card", "card_data"),
        ("recurring", "rule", "rule_data"),
        (SC, "scenario", None),
    ]:
        payload = own[data] if data else {"name": "Revisão"}
        if path == "categories":
            payload["kind"] = "expense"
        assert deny("put", f"{path}/{foreign[key]}", payload) == deny(
            "put", f"{path}/999999", payload
        )
    deny("delete", f"transactions/{foreign['transaction']}")
    deny("delete", foreign["route"])
    deny("get", foreign["route"] + "/projection")
    deny("get", own["route"] + f"/projection?comparison_id={foreign['scenario']}")
    deny("post", foreign["route"] + "/convert", foreign["conversion"])
    deny("post", f"{SC}/{foreign['converted']}/convert", foreign["conversion"])
    for op in ("confirm", "skip"):
        deny("post", foreign["occurrence"] + "/" + op, foreign["confirmation"])
    ids = [row["id"] for row in c.get(API + "categories").json()]
    deny("put", "categories/order", {"ids": [*ids[:-1], foreign["category"]]})
    deny("post", "accounts", dict(own["account_data"], user_id=foreign["account"]))
    deny(
        "post",
        f"{INV}/{own['invoice']['id']}/payments",
        dict(own["payment"], user_id=foreign["account"]),
    )
    deny(
        "put",
        "settings",
        dict(c.get(API + "settings").json(), user_id=foreign["account"]),
    )
    for key in ("category_id", "account_id"):
        bad = dict(own["entry"], **{key: foreign[key.removesuffix("_id")]})
        deny("post", "transactions", bad)
        deny("put", f"transactions/{own['transaction']}", bad)
        deny("post", "recurring", dict(own["rule_data"], **{key: bad[key]}))
    transfer = dict(
        own["entry"],
        kind="transfer",
        category_id=None,
        destination_account_id=foreign["account"],
    )
    deny("post", "transactions", transfer)
    deny(
        "post",
        "recurring",
        dict(
            own["rule_data"],
            account_id=None,
            payment_method="credit",
            card_id=foreign["card"],
        ),
    )
    deny(
        "post",
        "transactions",
        dict(
            own["entry"],
            kind="investment_contribution",
            category_id=None,
            account_id=foreign["account"],
        ),
    )
    for key in ("category_id", "card_id"):
        deny(
            "post",
            "credit/purchases",
            dict(own["purchase"], **{key: foreign[key.removesuffix("_id")]}),
        )
    deny("post", f"{INV}/{foreign['invoice']['id']}/payments", own["payment"])
    deny("post", f"{INV}/{own['invoice']['id']}/payments", foreign["payment"])
    deny("post", foreign["preview"], foreign["move"])
    deny(
        "post",
        foreign["preview"].replace("/preview", "/change"),
        dict(foreign["move"], confirmed_impact=foreign["impact"].json()),
    )
    purchase = {
        "description": "Simulação",
        "purchase_date": DAY,
        "amount_minor": 1000,
        "account_id": own["account"],
    }
    for ref in ({"account_id": foreign["account"]}, {"card_id": foreign["card"]}):
        deny("post", SC, {**own["scenario_data"], **ref})
        deny(
            "post",
            "planning/simulate",
            {"horizon_months": 3, "purchase": {**purchase, **ref}},
        )
    deny(
        "post",
        "planning/simulate",
        {
            "horizon_months": 3,
            "purchase": purchase,
            "comparison_id": foreign["scenario"],
        },
    )
    for path in [
        "transactions?account_id=",
        "transactions?category_id=",
        "credit/invoices?card_id=",
    ]:
        key = path.split("?")[1].split("_")[0]
        assert (
            c.get(API + path + str(foreign[key])).content
            == c.get(API + path + "999999").content
        )


def test_isolation(site: Installation, monkeypatch):
    monkeypatch.setattr("finance_app.planning.routes.today", lambda: date(2024, 2, 10))
    monkeypatch.setattr("finance_app.accounts.today", lambda: date(2024, 2, 10))
    a, b = site.client(), site.client()
    a.headers.update(sign_in(a, site.password))
    b.headers.update(sign_in(b, site.second(), "b@example.org"))
    assert a.get(API + "auth/me").json()["role"] == "admin"
    assert b.get(API + "auth/me").json()["role"] == "user"
    empty = snapshot(b)
    first = seed(a, "ExclusivoA")
    assert snapshot(b) == empty
    baseline = snapshot(a)
    second = seed(b, "ExclusivoB")
    assert snapshot(a) == baseline
    other = snapshot(b)
    assert b"ExclusivoA" in baseline["exports/transactions"]
    assert b"ExclusivoA" not in other["exports/transactions"]
    with ThreadPoolExecutor(2) as pool:
        tasks = [
            pool.submit(attacks, a, first, second),
            pool.submit(attacks, b, second, first),
        ]
        for job in tasks:
            job.result()
    assert snapshot(a) == baseline
    assert snapshot(b) == other
    for c in (a, b):
        assert (
            c.post(
                API + "accounts",
                json=first["account_data"],
                headers={"Sec-Fetch-Site": "cross-site"},
            ).status_code
            == 403
        )
        assert (
            c.post(
                API + "accounts",
                json=first["account_data"],
                headers={"origin": "https://untrusted.example.org"},
            ).status_code
            == 403
        )
        assert (
            c.post(
                API + "accounts",
                json=first["account_data"],
                headers={"X-CSRF-Token": (b if c is a else a).headers["X-CSRF-Token"]},
            ).status_code
            == 403
        )
    assert not any(
        "/backups" in path for path in a.get("/openapi.json").json()["paths"]
    )
    assert a.post(API + "auth/logout").status_code == 204
    assert a.get(API + "exports/transactions").status_code == 401
    assert a.get(API + "dashboard?year=2024").status_code == 401
    assert snapshot(b) == other
    assert a.post(API + "backups").status_code in (404, 405)
    assert a.get(API + "backups/database").status_code == 404
    with Session(engine_for(site.path)) as db, pytest.raises(ValueError):
        db.scalars(select(Account)).all()
    with Session(engine_for(site.path), info={"user_id": 1}) as db:
        assert find_owned(db, Account, second["account"]) is None
        assert list(db.scalars(select(Account.id))) == [first["account"]]
        assert db.get(Account, second["account"]) is None
        assert db.scalar(select(func.count()).select_from(Account)) == 1
        assert list(db.scalars(select(Account.id).subquery().select())) == [
            first["account"]
        ]
        assert (
            db.scalar(select(func.sum(Account.opening_balance_minor)))
            == first["account_data"]["opening_balance_minor"]
        )
        with pytest.raises(ValueError):
            db.add(Account(user_id=2))
            db.flush()
        db.rollback()
        account = db.get_one(Account, first["account"])
        account.user_id = 2
        with pytest.raises(ValueError):
            db.flush()
        db.rollback()
        with pytest.raises(ValueError):
            db.execute(update(Account).values(name="Acesso global"))
        assert snapshot(b) == other
