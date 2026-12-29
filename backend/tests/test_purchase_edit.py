"""Synthetic purchases, paid history and cross-owner corrections."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import Installation, sign_in

ROOT = "/api/v1/credit"


@pytest.fixture
def purchase(site: Installation):
    a = site.client()
    a.headers.update(sign_in(a, site.password))
    card = a.post(
        ROOT + "/cards", json={"name": "Synthetic", "closing_day": 20, "due_day": 28}
    ).json()["id"]
    original = {
        "card_id": card,
        "description": "Synthetic purchase",
        "amount_minor": 70129,
        "purchase_date": "2024-02-10",
        "installment_count": 5,
        "category_id": None,
    }
    response = a.post(ROOT + "/purchases", json=original)
    assert response.status_code == 201
    path = ROOT + "/purchases/" + str(response.json()["id"])
    return a, path


def edit_payload():
    return {
        "description": "Corrected synthetic",
        "amount_minor": 70121,
        "category_id": None,
    }


def preview(client, path, payload=None):
    response = client.post(path + "/preview", json=payload or edit_payload())
    assert response.status_code == 200, response.text
    return response.json()


def test_edit_preserves_ids_cycles_dates_and_exact_cents(purchase):
    a, path = purchase
    before = a.get(ROOT + "/invoices").json()
    impact = preview(a, path)
    assert sum(p["new_amount_minor"] for p in impact["installments"]) == 70121
    response = a.put(path, json={**edit_payload(), "confirmed_impact": impact})
    assert response.status_code == 200, response.text
    assert response.json()["amount_minor"] == 70121
    after = a.get(ROOT + "/invoices").json()
    assert [
        (i["id"], i["cycle"], i["closing_date"], i["due_date"], i["items"][0]["id"])
        for i in before
    ] == [
        (i["id"], i["cycle"], i["closing_date"], i["due_date"], i["items"][0]["id"])
        for i in after
    ]
    assert [i["items"][0]["amount_minor"] for i in after] == [
        14025,
        14024,
        14024,
        14024,
        14024,
    ]
    assert all(i["items"][0]["description"] == "Corrected synthetic" for i in after)


def test_preview_is_read_only_and_invalid_changes_are_atomic(purchase):
    a, path = purchase
    before = a.get(ROOT + "/invoices").json()
    preview(a, path)
    assert a.get(ROOT + "/invoices").json() == before
    for payload in (
        {**edit_payload(), "amount_minor": 2},
        {**edit_payload(), "amount_minor": 0},
        {**edit_payload(), "user_id": 2},
        {**edit_payload(), "card_id": 1},
    ):
        assert a.post(path + "/preview", json=payload).status_code == 422
    impact = preview(a, path)
    impact["installments"][0]["new_amount_minor"] += 1
    assert (
        a.put(path, json={**edit_payload(), "confirmed_impact": impact}).status_code
        == 409
    )
    assert a.get(ROOT + "/invoices").json() == before


def test_cross_owner_read_preview_write_and_category_are_denied(site, purchase):
    a, path = purchase
    b = site.client()
    b.headers.update(sign_in(b, site.second(), "b@example.org"))
    impact = preview(a, path)
    before = a.get(ROOT + "/invoices").json()
    assert b.get(path).status_code == 404
    assert b.post(path + "/preview", json=edit_payload()).status_code == 404
    assert (
        b.put(path, json={**edit_payload(), "confirmed_impact": impact}).status_code
        == 404
    )
    category = b.post(
        "/api/v1/categories", json={"name": "Private B", "kind": "expense"}
    ).json()["id"]
    bad = {**edit_payload(), "category_id": category}
    assert a.post(path + "/preview", json=bad).status_code == 422
    assert a.put(path, json={**bad, "confirmed_impact": impact}).status_code == 422
    assert a.get(ROOT + "/invoices").json() == before
    # Admin A has the same restrictions when trying to read B.
    card = b.post(
        ROOT + "/cards", json={"name": "B", "closing_day": 20, "due_day": 28}
    ).json()["id"]
    other = b.post(
        ROOT + "/purchases",
        json={
            "card_id": card,
            "description": "B",
            "purchase_date": "2024-02-10",
            "amount_minor": 901,
        },
    ).json()["id"]
    assert a.get(ROOT + f"/purchases/{other}").status_code == 404


def test_payment_after_preview_prevents_edit(purchase):
    a, path = purchase
    impact = preview(a, path)
    account = a.post(
        "/api/v1/accounts",
        json={
            "name": "Synthetic",
            "kind": "cash",
            "opening_balance_date": "2020-01-01",
            "opening_balance_minor": 90000,
        },
    ).json()["id"]
    invoice = a.get(ROOT + "/invoices").json()[0]
    assert (
        a.post(
            ROOT + f"/invoices/{invoice['id']}/payments",
            json={"account_id": account, "amount_minor": 10, "paid_date": "2024-02-10"},
        ).status_code
        == 201
    )
    before = a.get(ROOT + "/invoices").json()
    assert (
        a.put(path, json={**edit_payload(), "confirmed_impact": impact}).status_code
        == 409
    )
    assert a.post(path + "/preview", json=edit_payload()).status_code == 409
    assert a.get(ROOT + "/invoices").json() == before


def test_cancelled_purchase_cannot_be_rewritten(site, purchase):
    a, path = purchase
    item = a.get(ROOT + "/invoices").json()[0]["items"][0]
    site.execute("UPDATE card_installments SET cancelled=1 WHERE id=?", (item["id"],))
    assert a.post(path + "/preview", json=edit_payload()).status_code == 409


def test_concurrent_confirmations_accept_one_revision(site, purchase):
    a, path = purchase
    other = site.client()
    other.headers.update(sign_in(other, site.password))
    impact = preview(a, path)
    payload = {**edit_payload(), "confirmed_impact": impact}
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(
            pool.map(lambda c: c.put(path, json=payload).status_code, (a, other))
        )
    assert sorted(statuses) == [200, 409]
    assert a.get(path).json()["amount_minor"] == edit_payload()["amount_minor"]


def test_edit_keeps_manual_invoice_assignment_and_archived_category(site, purchase):
    a, path = purchase
    invoices = a.get(ROOT + "/invoices").json()
    first = invoices[0]["items"][0]["id"]
    target = invoices[1]["id"]
    site.execute(
        "UPDATE card_installments SET invoice_id=? WHERE id=?", (target, first)
    )
    category = a.post(
        "/api/v1/categories", json={"name": "Synthetic category", "kind": "expense"}
    ).json()["id"]
    payload = {**edit_payload(), "category_id": category}
    impact = preview(a, path, payload)
    assert impact["installments"][0]["invoice_id"] == target
    assert a.put(path, json={**payload, "confirmed_impact": impact}).status_code == 200
    site.execute("UPDATE categories SET is_archived=1 WHERE id=?", (category,))
    payload["description"] = "Archived category retained"
    impact = preview(a, path, payload)
    assert a.put(path, json={**payload, "confirmed_impact": impact}).status_code == 200
    assert site.execute(
        "SELECT invoice_id FROM card_installments WHERE id=?", (first,)
    ) == [(target,)]
    assert a.get(path).json()["category_id"] == category
