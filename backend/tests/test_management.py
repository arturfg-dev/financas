"""Authenticated administrative actions and adversarial one-time redemption."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.parse import urlsplit

import pytest
from conftest import OWNER, Installation, csrf, sign_in
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from finance_app.auth import grants, sessions
from finance_app.auth.models import User
from finance_app.auth.recovery import recover_admin
from finance_app.database import engine_for
from finance_app.main import app

API = "/api/v1/auth"
ADMIN = "/api/v1/admin"
INV = ADMIN + "/invitations"
USERS = ADMIN + "/users"
EVENTS = ADMIN + "/audit-events"
MAIL = "new+person@example.org"


def signed(
    site: Installation, password: str | None = None, email: str = OWNER
) -> TestClient:
    c = site.client()
    c.headers.update(sign_in(c, password or site.password, email))
    return c


def anonymous(site: Installation) -> TestClient:
    c = site.client()
    c.headers.update(csrf(c))
    return c


def token(reply, kind):
    assert reply.status_code == 201
    assert reply.headers["cache-control"] == "no-store"
    body = reply.json()
    assert set(body) == {"id", "link", "expires_at"}
    link = urlsplit(body["link"])
    assert link.path == "/" and not link.query and link.fragment.startswith(kind + "=")
    value = link.fragment.partition("=")[2]
    assert len(value) == 43 and value != body["id"]
    return value


def create(c, email=MAIL):
    return c.post(INV, json={"email": email})


def registration(code):
    return {
        "email": MAIL.upper(),
        "display_name": "Nova pessoa",
        "password": secrets.token_urlsafe(24),
        "token": code,
    }


def test_private_registration_and_defaults(site: Installation):
    admin = signed(site)
    assert (
        admin.post(
            "/api/v1/categories", json={"name": "Secreta", "kind": "expense"}
        ).status_code
        == 201
    )
    issue = create(admin)
    value = token(issue, "invite")
    assert site.execute("select token_hash from user_invitations") == [
        (sessions.digest(value),)
    ]
    assert value not in admin.get(INV).text
    assert create(admin, OWNER.swapcase()).status_code == 409
    c = anonymous(site)
    form = registration(value)
    proof = {"token": value, "email": MAIL}
    assert c.post(API + "/validate-invitation", json=proof).status_code == 204
    assert c.post(API + "/register", json={**form, "email": OWNER}).status_code == 400
    for extra in (
        {"role": "admin"},
        {"user_id": 1},
        {"is_active": False},
        {"password_hash": "invalido"},
    ):
        reply = c.post(API + "/register", json={**form, **extra})
        assert reply.status_code == 422 and value not in reply.text
    assert (
        c.post(API + "/register", json={**form, "password": "curta"}).status_code == 422
    )
    assert c.post(API + "/register", json=form).status_code == 201
    assert c.get(API + "/me").status_code == 401
    assert anonymous(site).post(API + "/register", json=form).status_code == 400
    assert create(admin, MAIL).status_code == 409
    member = signed(site, form["password"], MAIL)
    assert member.get(API + "/me").json()["role"] == "user"
    assert member.get("/api/v1/accounts").json() == []
    assert member.get("/api/v1/settings").json()["onboarding"] == "new"
    assert len(member.get("/api/v1/categories").json()) == 15
    assert "Secreta" not in member.get("/api/v1/categories").text
    assert site.execute("SELECT count(*) FROM user_settings") == [(2,)]
    assert site.execute("SELECT accepted_by_user_id FROM user_invitations") == [(2,)]
    assert site.execute("PRAGMA foreign_key_check") == []
    for url in [USERS, INV, EVENTS]:
        res = admin.get(url)
        assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
        for secret in [
            value,
            form["password"],
            "password_hash",
            "token_hash",
            "$argon2",
            "Secreta",
        ]:
            assert secret not in res.text
    assert site.execute("SELECT role FROM users WHERE id=2") == [("user",)]
    assert admin.get(EVENTS).json()[0]["event"] == "login"


def test_every_admin_operation_requires_role_and_origin(site: Installation):
    b = signed(site, site.second(), "b@example.org")
    admin = signed(site)
    anon = anonymous(site)
    count = 0
    for path, ops in app.openapi()["paths"].items():
        if not path.startswith(ADMIN + "/"):
            continue
        path = path.replace("{user_id}", "2").replace("{invitation_id}", "missing")
        for method in ops:
            data = {"email": MAIL} if path == INV and method == "post" else None
            assert anon.request(method, path, json=data).status_code == 401
            assert b.request(method, path, json=data).status_code == 403
            if method != "get":
                assert (
                    admin.request(
                        method, path, json=data, headers={"X-CSRF-Token": "0" * 64}
                    ).status_code
                    == 403
                )
            count += 1
    assert count == 9
    assert admin.post(USERS + "/1/disable").status_code == 409
    assert admin.post(USERS + "/1/password-reset").status_code == 409
    assert admin.post(INV, json={"email": MAIL, "role": "admin"}).status_code == 422
    assert (
        admin.post(
            INV, json={"email": MAIL}, headers={"origin": "http://example.net"}
        ).status_code
        == 403
    )
    assert admin.get(EVENTS + "?token=hidden").status_code == 400
    assert len(admin.get(EVENTS + "?limit=2").json()) == 2
    site.now += 300
    assert admin.get(EVENTS).status_code == 403
    assert create(admin).status_code == 403
    assert admin.post(USERS + "/2/password-reset").status_code == 403
    assert (
        admin.post(
            API + "/reauthenticate", json={"password": site.password}
        ).status_code
        == 204
    )
    admin.headers.update(csrf(admin))
    assert create(admin).status_code == 201


def test_invitation_expiry_reissue_cancel_and_abuse(site: Installation):
    admin = signed(site)
    first = create(admin)
    old = token(first, "invite")
    second = create(admin, MAIL.upper())
    replacement = token(second, "invite")
    c = anonymous(site)
    assert c.post(API + "/register", json=registration(old)).status_code == 400
    assert admin.delete(INV + "/" + second.json()["id"]).status_code == 204
    assert c.post(API + "/register", json=registration(replacement)).status_code == 400
    fresh = create(admin)
    value = token(fresh, "invite")
    assert fresh.json()["expires_at"] == site.now + 48 * 3600
    site.now += 48 * 3600
    c = anonymous(site)
    assert c.post(API + "/register", json=registration(value)).status_code == 400
    for _ in range(5):
        assert (
            c.post(
                API + "/validate-invitation", json={"email": MAIL, "token": value}
            ).status_code
            == 400
        )
    assert (
        c.post(
            API + "/validate-invitation", json={"email": MAIL, "token": value}
        ).status_code
        == 429
    )
    assert site.execute("SELECT COUNT(*) FROM users") == [(1,)]


def test_reset_revokes_sessions_handles_reissue_replay_and_expiry(site: Installation):
    original = site.second()
    admin = signed(site)
    user = signed(site, original, "b@example.org")
    more = signed(site, original, "b@example.org")
    path = USERS + "/2/password-reset"
    old = token(admin.post(path), "reset")
    new = token(admin.post(path), "reset")
    assert old != new
    password = secrets.token_urlsafe(24)
    c = anonymous(site)
    body = {"token": new, "new_password": password}
    assert (
        c.post(API + "/reset-password", json={**body, "token": old}).status_code == 400
    )
    assert (
        c.post(API + "/reset-password", json={**body, "user_id": 1}).status_code == 422
    )
    assert c.post(API + "/reset-password", json=body).status_code == 204
    assert c.get(API + "/me").status_code == 401
    for peer in (user, more):
        assert peer.get("/api/v1/accounts").status_code == 401
    assert anonymous(site).post(API + "/reset-password", json=body).status_code == 400
    assert (
        anonymous(site)
        .post(API + "/login", json={"email": "b@example.org", "password": original})
        .status_code
        == 401
    )
    signed(site, password, "b@example.org")
    issued = admin.post(path)
    code = token(issued, "reset")
    assert issued.json()["expires_at"] == site.now + 1800
    assert site.execute(
        "select count(*) from password_reset_tokens where used_at is not null"
    ) == [(1,)]
    events = admin.get(EVENTS)
    assert all(secret not in events.text for secret in (old, new, code, password))
    assert (
        site.execute(
            "SELECT actor_id,target_id FROM auth_audit_events WHERE event='password_reset_issued' AND success=1"
        )
        == [(1, 2)] * 3
    )
    site.now += 1800
    assert (
        anonymous(site)
        .post(API + "/reset-password", json={**body, "token": code})
        .status_code
        == 400
    )


@pytest.mark.parametrize("flow", ["register", "reset-password"])
def test_concurrent_use(site: Installation, flow: str, monkeypatch: pytest.MonkeyPatch):
    site.second()
    admin = signed(site)
    if flow == "register":
        body = registration(token(create(admin), "invite"))
    else:
        body = {
            "token": token(admin.post(USERS + "/2/password-reset"), "reset"),
            "new_password": secrets.token_urlsafe(27),
        }
    original = grants.HASHER.hash
    barrier = Barrier(2)

    def wait_at_hash(password):
        barrier.wait(timeout=10)
        return original(password)

    monkeypatch.setattr(grants.HASHER, "hash", wait_at_hash)
    clients = [anonymous(site), anonymous(site)]

    def consume(client):
        return client.post(API + "/" + flow, json=body).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(consume, clients)) == [
            201 if flow == "register" else 204,
            400,
        ]
    assert site.execute("PRAGMA foreign_key_check") == []
    assert site.execute("SELECT count(*) FROM users") == [
        (3 if flow == "register" else 2,)
    ]


def test_disable_enable_revocation_and_last_admin(site: Installation):
    pw = site.second()
    admin = signed(site)
    b = signed(site, pw, "b@example.org")
    code = token(admin.post(USERS + "/2/password-reset"), "reset")
    assert admin.post(USERS + "/2/disable").status_code == 204
    assert b.get(API + "/me").status_code == 401
    assert admin.post(USERS + "/2/enable").status_code == 204
    assert b.get(API + "/me").status_code == 401
    assert (
        anonymous(site)
        .post(
            API + "/reset-password",
            json={"token": code, "new_password": secrets.token_urlsafe(25)},
        )
        .status_code
        == 400
    )
    other = signed(site, pw, "b@example.org")
    assert admin.post(USERS + "/2/revoke-sessions").status_code == 204
    assert other.get(API + "/me").status_code == 401
    with Session(engine_for(site.path)) as db, db.begin():
        db.get_one(User, 2).role = "admin"
    other = signed(site, pw, "b@example.org")
    with ThreadPoolExecutor(2) as pool:
        statuses = [
            pool.submit(c.post, USERS + f"/{uid}/disable")
            for c, uid in ((admin, 2), (other, 1))
        ]
        assert sorted(job.result().status_code for job in statuses) == [204, 401]
    assert site.execute(
        "select count(*) from users where role='admin' and is_active=1"
    ) == [(1,)]


def test_offline_recovery_is_explicit_and_revokes_authority(site: Installation):
    pw = site.second()
    admin = signed(site)
    pending = token(create(admin), "invite")
    reset = token(admin.post(USERS + "/2/password-reset"), "reset")
    password = secrets.token_urlsafe(29)
    with pytest.raises(ValueError):
        recover_admin(site.path, "b@example.org", password)
    assert not (site.path.parent / "backups").exists()
    backup = recover_admin(site.path, OWNER, password)
    assert backup.is_file() and backup.stat().st_mode & 0o777 == 0o600
    assert admin.get(API + "/me").status_code == 401
    assert (
        anonymous(site).post(API + "/register", json=registration(pending)).status_code
        == 400
    )
    assert (
        anonymous(site)
        .post(API + "/reset-password", json={"token": reset, "new_password": password})
        .status_code
        == 400
    )
    assert signed(site, password).get(USERS).status_code == 200
    assert signed(site, pw, "b@example.org").get(USERS).status_code == 403
    assert site.execute(
        "select actor_id,target_id from auth_audit_events where event='admin_recovery_offline' and success=1"
    ) == [(None, 1)]


def test_anonymous_challenges_masking_and_attempt_limits(site: Installation):
    admin = signed(site)
    value = token(create(admin), "invite")
    c = site.client()
    form = registration(value)
    for path in ("/validate-invitation", "/register", "/reset-password"):
        assert c.post(API + path, json=form).status_code == 403
    c.headers.update(csrf(c))
    assert (
        c.post(
            API + "/register",
            json=form,
            headers={"origin": "https://wrong.example.org"},
        ).status_code
        == 403
    )
    assert (
        c.post(
            API + "/register",
            json=form,
            headers={"X-CSRF-Token": admin.headers["X-CSRF-Token"]},
        ).status_code
        == 403
    )
    assert (
        c.post(
            API + "/register", json=form, headers={"content-type": "text/plain"}
        ).status_code
        == 415
    )
    assert (
        c.post(API + "/register", json={**form, "token": "x" * 130}).status_code == 422
    )
    assert (
        c.post(API + "/register", json={**form, "token": "x" * 9000}).status_code == 413
    )
    assert admin.post(API + "/register", json=form).status_code in (403, 409)
    for _ in range(5):
        res = c.post(API + "/register", json={**form, "email": "wrong@example.org"})
        assert res.status_code == 400 and MAIL not in res.text and value not in res.text
    assert anonymous(site).post(API + "/register", json=form).status_code == 429
    body = {"token": value, "new_password": secrets.token_urlsafe(23)}
    for _ in range(5):
        assert c.post(API + "/reset-password", json=body).status_code == 400
    denied = c.post(API + "/reset-password", json=body)
    assert denied.status_code == 429 and int(denied.headers["retry-after"]) > 0
    site.now += 900
    assert anonymous(site).post(API + "/register", json=form).status_code == 201


def test_signup_rolls_back_preferences_and_acceptance_together(
    site: Installation, monkeypatch: pytest.MonkeyPatch
):
    from sqlalchemy.exc import SQLAlchemyError

    admin = signed(site)
    form = registration(token(create(admin), "invite"))
    c = anonymous(site)
    initialize = grants.initialize_preferences

    def fail_after_insert(db, uid):
        initialize(db, uid)
        db.flush()
        raise SQLAlchemyError("synthetic rollback")

    with monkeypatch.context() as patch:
        patch.setattr(grants, "initialize_preferences", fail_after_insert)
        assert c.post(API + "/register", json=form).status_code == 503
    assert site.execute("select count(*) from users") == [(1,)]
    assert site.execute("select count(*) from user_settings") == [(1,)]
    assert site.execute("select accepted_at from user_invitations") == [(None,)]
    assert c.post(API + "/register", json=form).status_code == 201


def test_revocation_between_proof_and_commit(
    site: Installation, monkeypatch: pytest.MonkeyPatch
):
    site.second()
    admin = signed(site)
    issued = create(admin)
    form = registration(token(issued, "invite"))
    reset = token(admin.post(USERS + "/2/password-reset"), "reset")
    original = grants.HASHER.hash

    def cancel_during_hash(value):
        assert admin.delete(INV + "/" + issued.json()["id"]).status_code == 204
        return original(value)

    with monkeypatch.context() as patch:
        patch.setattr(grants.HASHER, "hash", cancel_during_hash)
        assert anonymous(site).post(API + "/register", json=form).status_code == 400

    # Let only the reset expire. The fresh CSRF pre-session is still valid.
    site.now += 1799

    def expire_during_hash(value):
        site.now += 1
        return original(value)

    with monkeypatch.context() as patch:
        patch.setattr(grants.HASHER, "hash", expire_during_hash)
        response = anonymous(site).post(
            API + "/reset-password",
            json={"token": reset, "new_password": secrets.token_urlsafe(22)},
        )
        assert response.status_code == 400
    assert site.execute("SELECT count(*) FROM users") == [(2,)]
    assert site.execute("SELECT used_at FROM password_reset_tokens") == [(None,)]


def test_change_password_revokes_grants_and_pagination_hides_credentials(
    site: Installation,
):
    password = site.second()
    c = signed(site, password, "b@example.org")
    admin = signed(site)
    issued = create(admin)
    pending = token(issued, "invite")
    reset = token(admin.post(USERS + "/2/password-reset"), "reset")
    replacement = secrets.token_urlsafe(24)
    assert (
        c.post(
            API + "/change-password",
            json={"current_password": password, "new_password": replacement},
        ).status_code
        == 204
    )
    assert (
        anonymous(site)
        .post(API + "/reset-password", json={"token": reset, "new_password": password})
        .status_code
        == 400
    )
    assert admin.get(USERS + "?limit=1&after=1").json()[0]["id"] == 2
    assert admin.get(INV + "?limit=1&offset=0").json()[0]["id"] == issued.json()["id"]
    assert admin.get(INV + "?limit=1&limit=2").status_code == 400
    assert admin.get(EVENTS + "?before=abc").status_code == 400
    event = admin.get(EVENTS + "?limit=1").json()[0]
    assert all(
        row["id"] < event["id"]
        for row in admin.get(EVENTS + f"?before={event['id']}").json()
    )
    assert (
        admin.post(
            API + "/change-password",
            json={"current_password": site.password, "new_password": replacement},
        ).status_code
        == 204
    )
    assert (
        anonymous(site).post(API + "/register", json=registration(pending)).status_code
        == 400
    )


def test_offline_recovery_cli_and_backup_failure(
    site: Installation, monkeypatch: pytest.MonkeyPatch
):
    from finance_app.auth import __main__ as cli

    password = secrets.token_urlsafe(30)
    args = [
        "finance_app.auth",
        "recover-admin",
        "--offline",
        "--database",
        str(site.path),
    ]
    monkeypatch.setattr(cli.sys, "argv", args)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: OWNER)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: password)

    def fail_backup(path):
        raise OSError("synthetic failure")

    with monkeypatch.context() as patch:
        patch.setattr("finance_app.auth.recovery.create_backup", fail_backup)
        with pytest.raises(SystemExit) as interrupted:
            cli.main()
        assert interrupted.value.code == 1
    admin = signed(site)
    cli.main()
    assert admin.get(API + "/me").status_code == 401
    assert signed(site, password).get(API + "/me").json()["role"] == "admin"
    assert len(list((site.path.parent / "backups").glob("*.sqlite3"))) == 1
    monkeypatch.setattr(
        cli.sys, "argv", [args[0], args[1], "--database", str(site.path)]
    )
    with pytest.raises(SystemExit):
        cli.main()


def test_issuer_deactivation_retires_grants_and_cross_account_secrets(
    site: Installation,
):
    pw = site.second()
    regular = signed(site, pw, "b@example.org")
    admin = signed(site)
    issued = create(admin)
    code = token(issued, "invite")
    assert admin.delete(INV + "/" + code).status_code == 404
    assert site.execute("select revoked_at from user_invitations") == [(None,)]
    path = USERS + "/2/password-reset"
    recovery = token(admin.post(path), "reset")
    assert site.execute("select token_hash from password_reset_tokens") == [
        (sessions.digest(recovery),)
    ]
    assert not admin.get(INV).json()[0]["revoked_at"]
    assert admin.post(API + "/register", json=registration(code)).status_code in (
        403,
        409,
    )
    assert regular.get(API + "/me").json()["id"] == 2
    assert admin.post(API + "/logout-all").status_code == 204
    assert admin.get(EVENTS).status_code == 401
    with Session(engine_for(site.path)) as db, db.begin():
        db.get_one(User, 1).is_active = False
    with Session(engine_for(site.path)) as db, db.begin():
        db.get_one(User, 1).is_active = True
    assert (
        anonymous(site).post(API + "/register", json=registration(code)).status_code
        == 400
    )
    assert (
        anonymous(site)
        .post(
            API + "/reset-password",
            json={"new_password": secrets.token_urlsafe(25), "token": recovery},
        )
        .status_code
        == 400
    )
    assert site.execute("select count(*) from users") == [(2,)]


def test_failure_denies_role_bypass_and_signup_without_matching_email(
    site: Installation,
):
    admin = signed(site)
    assert create(admin, "invalid").status_code == 422
    pending = create(admin)
    code = token(pending, "invite")
    token_proof = {"token": code, "email": MAIL}
    c = anonymous(site)
    assert (
        c.post(
            API + "/validate-invitation", json={**token_proof, "email": OWNER}
        ).status_code
        == 400
    )
    assert c.post(API + "/validate-invitation", json=token_proof).status_code == 204
    assert (
        c.post(
            API + "/register", json={**registration(code), "display_name": "  "}
        ).status_code
        == 422
    )
    assert (
        c.post(
            API + "/register", json={**registration(code), "display_name": "a\u0000b"}
        ).status_code
        == 422
    )
    assert c.post(API + "/register", json=registration(code)).status_code == 201
    assert c.post(API + "/register", json=registration(code)).status_code == 403
    assert admin.delete(INV + "/" + pending.json()["id"]).status_code == 404
    assert admin.post(USERS + "/99999/disable").status_code == 404
    assert admin.get(USERS + "?limit=101").status_code == 422
    assert admin.post(USERS + "/2/disable").status_code == 204
    assert admin.post(USERS + "/2/password-reset").status_code == 409
    assert admin.post(USERS + "/2/enable").status_code == 204
    actor = signed(site, site.password)
    assert actor.get(EVENTS).status_code == 200
    assert site.execute(
        "select count(*) from auth_audit_events where actor_id=1 and target_id=2 and success=1 and event in ('user_disabled','user_enabled')"
    ) == [(2,)]
