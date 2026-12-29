"""An old tab must never silently switch its financial or administrative owner."""

from conftest import Installation, csrf, sign_in


def test_new_cookie_cannot_replace_the_identity_of_an_open_document(site: Installation):
    old = site.client()
    old_csrf = sign_in(old, site.password)
    me = old.get("/api/v1/auth/me")
    public = me.headers["x-session-view"]
    assert public == old.get("/api/v1/auth/sessions").json()[0]["id"]
    assert public not in old.cookies.values()
    member = site.client()
    new_csrf = sign_in(member, site.second(), "b@example.org")
    old.cookies.clear()
    old.cookies.update(member.cookies)
    headers = {"X-Session-View": public}
    for path in (
        "accounts",
        "exports/transactions",
        "dashboard?year=2024",
        "auth/me",
        "auth/csrf",
        "admin/users",
    ):
        assert old.get("/api/v1/" + path, headers=headers).status_code == 401, path
    payload = {
        "name": "Cadastro de outra aba",
        "kind": "cash",
        "opening_balance_date": "2024-01-01",
        "opening_balance_minor": 100,
    }
    for token in [old_csrf, new_csrf]:
        assert (
            old.post(
                "/api/v1/accounts", json=payload, headers={**headers, **token}
            ).status_code
            == 401
        )
    assert member.get("/api/v1/accounts").json() == []
    assert (
        old.post("/api/v1/auth/logout", headers={**headers, **new_csrf}).status_code
        == 401
    )
    assert member.get("/api/v1/auth/me").status_code == 200


def test_passive_observation_cannot_keep_session_alive(site: Installation):
    c = site.client()
    sign_in(c, site.password)
    initial = c.get("/api/v1/auth/me")
    until = int(initial.headers["x-session-until"])
    site.now += 400
    check = c.get("/api/v1/auth/me", headers={"X-Session-Check": "passive"})
    assert int(check.headers["x-session-until"]) == until
    assert check.headers["x-session-view"] == initial.headers["x-session-view"]
    assert int(c.get("/api/v1/accounts").headers["x-session-until"]) > until
    site.now += 86400
    assert (
        c.get("/api/v1/auth/me", headers={"X-Session-Check": "passive"}).status_code
        == 401
    )


def test_admin_rotation_invalidates_previous_view(site: Installation):
    c = site.client()
    headers = sign_in(c, site.password)
    view = c.get("/api/v1/auth/me").headers["x-session-view"]
    headers["X-Session-View"] = view
    rotated = c.post(
        "/api/v1/auth/reauthenticate", headers=headers, json={"password": site.password}
    )
    assert rotated.status_code == 204
    new = rotated.headers["x-session-view"]
    assert view != new
    assert (
        c.get("/api/v1/admin/users", headers={"X-Session-View": view}).status_code
        == 401
    )
    assert (
        c.get("/api/v1/admin/users", headers={"X-Session-View": new}).status_code == 200
    )
    assert (
        c.post(
            "/api/v1/admin/invitations",
            json={"email": "demo@example.org"},
            headers={**csrf(c), "X-Session-View": view},
        ).status_code
        == 401
    )
    assert c.get("/api/v1/admin/invitations").json() == []
    assert (
        c.get("/api/v1/accounts", headers=[("X-Session-View", new)] * 2).status_code
        == 401
    )
