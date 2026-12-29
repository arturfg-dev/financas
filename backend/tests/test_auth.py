"""Synthetic-only HTTP security tests. No production overrides or real credentials."""

import hashlib
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from conftest import Installation, csrf, sign_in
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from finance_app.auth import sessions
from finance_app.auth.config import Policy
from finance_app.auth.models import User
from finance_app.auth.passwords import HASHER
from finance_app.database import engine_for
from finance_app.main import app

BASE = "http://localhost"
API = "/api/v1/auth"
OWNER = "owner+family@example.org"


def test_session_cookie_csrf_fixation_and_logout(site: Installation) -> None:
    c = site.client()
    assert c.get(API + "/me").status_code == 401
    challenge = csrf(c)
    before = dict(c.cookies)
    assert len(before) == 1
    auth = sign_in(c, site.password, "  OWNER+Family@EXAMPLE.ORG ")
    assert auth != challenge
    assert len(c.cookies) == 1
    secret = next(iter(c.cookies.values()))
    assert secret not in before.values()
    assert len(secret) == 43
    assert site.execute("SELECT count(*) FROM auth_pre_sessions") == [(0,)]
    assert site.execute("SELECT token_hash,csrf_hash FROM auth_sessions") == [
        (
            hashlib.sha256(secret.encode()).digest(),
            hashlib.sha256(auth["X-CSRF-Token"].encode()).digest(),
        )
    ]
    me = c.get(API + "/me")
    assert me.status_code == 200 and me.json()["role"] == "admin"
    assert secret not in me.text and site.password not in me.text
    assert c.post(API + "/logout", headers=challenge).status_code == 403
    attacker = site.client()
    attacker.cookies.update(before)
    assert attacker.get(API + "/me").status_code == 401
    assert (
        attacker.post(
            API + "/login",
            json={"email": OWNER, "password": site.password},
            headers=challenge,
        ).status_code
        == 403
    )
    replay = site.client()
    replay.cookies.update(c.cookies)
    assert c.post(API + "/logout", headers=auth).status_code == 204
    assert not c.cookies
    assert replay.get(API + "/me").status_code == 401
    assert replay.post(API + "/logout", headers=auth).status_code == 401


def test_cross_origin_and_anonymous_csrf(site: Installation) -> None:
    c = site.client()
    token = csrf(c)
    values = {"email": OWNER, "password": site.password}
    for headers in (
        {},
        {"X-CSRF-Token": "invalid"},
        csrf(site.client()),
        {**token, "Origin": "null"},
        {**token, "Origin": "http://evil.example"},
        {**token, "Sec-Fetch-Site": "cross-site"},
    ):
        assert c.post(API + "/login", json=values, headers=headers).status_code == 403
    assert c.post(API + "/login", data=values, headers=token).status_code == 415
    assert (
        c.get(API + "/csrf", headers={"origin": "http://evil.example"}).status_code
        == 403
    )
    assert c.get(API + "/csrf", headers={"host": "evil.example"}).status_code == 400
    assert (
        c.options(
            API + "/login",
            headers={
                "origin": "https://evil.example",
                "access-control-request-method": "POST",
            },
        ).headers.get("access-control-allow-origin")
        is None
    )
    c.headers.pop("origin")
    assert c.post(API + "/login", json=values, headers=token).status_code == 403
    assert not site.execute("SELECT * FROM auth_sessions")
    c.headers["origin"] = BASE
    site.now += 600
    assert c.post(API + "/login", json=values, headers=token).status_code == 403


def test_expiry_idle_absolute_renewal_and_disabled(site: Installation) -> None:
    first = site.client()
    sign_in(first, site.password)
    site.now += 299
    assert first.get(API + "/me").status_code == 200
    assert site.execute("select last_seen_at from auth_sessions") == [(site.now - 299,)]
    site.now += 1
    assert first.get(API + "/me").status_code == 200
    assert site.execute("select last_seen_at,expires_at from auth_sessions") == [
        (site.now, site.now + 86400)
    ]
    site.now += 86400
    assert first.get(API + "/me").status_code == 401
    c = site.client()
    sign_in(c, site.password)
    for _ in range(7):
        site.now += 86399
        assert c.get(API + "/me").status_code == 200
    site.now += 7
    assert c.get(API + "/me").status_code == 401
    other = site.client()
    sign_in(other, site.password)
    site.execute("UPDATE users SET is_active=0")
    assert other.get(API + "/me").status_code == 401
    assert other.get(API + "/sessions").status_code == 401


def test_sessions_are_personal_and_logout_all_is_persistent(site: Installation) -> None:
    b_password = site.second()
    first, second, other = site.client(), site.client(), site.client()
    a = sign_in(first, site.password)
    second_csrf = sign_in(second, site.password)
    b = sign_in(other, b_password, "b@example.org")
    a_rows = first.get(API + "/sessions").json()
    b_rows = other.get(API + "/sessions").json()
    assert len(a_rows) == 2 and len(b_rows) == 1
    assert sum(row["current"] for row in a_rows) == 1
    assert {row["id"] for row in a_rows}.isdisjoint({row["id"] for row in b_rows})
    assert other.get(API + "/me").json()["role"] == "user"
    assert (
        first.delete(API + "/sessions/" + b_rows[0]["id"], headers=a).status_code == 404
    )
    assert (
        other.delete(API + "/sessions/" + a_rows[0]["id"], headers=b).status_code == 404
    )
    assert (
        first.delete(API + "/sessions/" + b_rows[0]["id"], headers=b).status_code == 403
    )
    assert first.get("/api/v1/accounts").status_code == 200
    assert other.get("/api/v1/accounts").status_code == 200
    assert (
        first.get(
            API + "/me",
            headers={"authorization": "Bearer " + next(iter(other.cookies.values()))},
        ).json()["id"]
        == 1
    )
    public_id = next(row["id"] for row in a_rows if not row["current"])
    attacker = site.client()
    attacker.cookies.set("finance_session", public_id)
    assert attacker.get(API + "/me").status_code == 401
    assert (
        first.delete(API + "/sessions/" + public_id, headers=second_csrf).status_code
        == 403
    )
    assert first.delete(API + "/sessions/" + public_id, headers=a).status_code == 204
    assert second.get(API + "/me").status_code == 401
    assert first.get(API + "/me").status_code == 200
    sign_in(second, site.password)
    engine_for(site.path).dispose()
    assert first.get(API + "/me").status_code == 200
    assert first.post(API + "/logout-all", headers=a).status_code == 204
    assert first.get(API + "/me").status_code == 401
    assert second.get(API + "/me").status_code == 401
    assert other.get(API + "/me").status_code == 200
    assert site.execute(
        "SELECT count(*) FROM auth_sessions WHERE user_id=1 AND revoked_at IS NULL"
    ) == [(0,)]


def test_password_change_revokes_every_session_and_outstanding_tokens(
    site: Installation,
) -> None:
    a, other = site.client(), site.client()
    token = sign_in(a, site.password)
    sign_in(other, site.password)
    old_hash = site.execute("SELECT password_hash FROM users")[0][0]
    site.execute(
        "INSERT INTO password_reset_tokens(id,user_id,issued_by_user_id,token_hash,created_at,expires_at) VALUES('reset',1,1,randomblob(32),?,?)",
        (site.now, site.now + 1800),
    )
    url = API + "/change-password"
    new = "  " + "É💡 expressão " * 7
    for invalid in ("short", "a" * 129, site.password):
        response = a.post(
            url,
            headers=token,
            json={"current_password": site.password, "new_password": invalid},
        )
        assert response.status_code == 422
        assert site.password not in response.text
    assert (
        a.post(
            url, headers=token, json={"current_password": "wrong", "new_password": new}
        ).status_code
        == 401
    )
    assert other.get(API + "/me").status_code == 200
    site.now += 1
    response = a.post(
        url,
        headers=token,
        json={"current_password": site.password, "new_password": new},
    )
    assert response.status_code == 204 and not response.content and not a.cookies
    assert other.get(API + "/me").status_code == 401
    assert site.execute("SELECT revoked_at FROM password_reset_tokens") == [(site.now,)]
    encoded = site.execute("SELECT password_hash FROM users")[0][0]
    assert encoded.startswith("$argon2id$") and encoded != old_hash
    assert HASHER.verify(new, encoded) and not HASHER.verify(new.strip(), encoded)
    assert (
        a.post(
            API + "/login",
            headers=csrf(a),
            json={"email": OWNER, "password": site.password},
        ).status_code
        == 401
    )
    sign_in(a, new)


def test_reauthentication_rotates_secret_preserves_deadline_and_requires_current_password(
    site: Installation,
) -> None:
    c = site.client()
    headers = sign_in(c, site.password)
    previous = site.client()
    previous.cookies.update(c.cookies)
    deadline = site.execute("select absolute_expires_at from auth_sessions")[0][0]
    site.now += 600
    path = API + "/reauthenticate"
    assert c.post(path, headers=headers, json={"password": "wrong"}).status_code == 401
    assert (
        c.post(path, headers=headers, json={"password": site.password}).status_code
        == 204
    )
    assert c.cookies != previous.cookies
    assert previous.get(API + "/me").status_code == 401
    assert c.get(API + "/me").status_code == 200
    assert site.execute(
        "select absolute_expires_at,reauthenticated_at from auth_sessions where revoked_at IS NULL"
    ) == [(deadline, site.now)]
    assert c.post(API + "/logout", headers=headers).status_code == 403
    assert c.post(API + "/logout", headers=csrf(c)).status_code == 204


def test_credentials_indistinguishable_and_secret_inputs_never_echo(
    site: Installation, caplog: pytest.LogCaptureFixture
) -> None:
    c = site.client()
    token = csrf(c)
    invalid = secrets.token_urlsafe(22)

    def attempt(email: str) -> tuple[int, bytes]:
        reply = c.post(
            API + "/login", headers=token, json={"email": email, "password": invalid}
        )
        return reply.status_code, reply.content

    miss = attempt("absent@example.org")
    assert miss[0] == 401
    assert miss == attempt(OWNER) == attempt("invalid")
    site.execute("UPDATE users SET is_active=0")
    assert miss == attempt(OWNER)
    assert (
        c.post(
            API + "/login",
            headers=token,
            json={"email": OWNER, "password": site.password},
        ).status_code
        == 401
    )
    site.execute("UPDATE users SET is_active=1")
    for extra in (
        {"role": "admin"},
        {"user_id": 2},
        {"is_active": True},
        {"password_hash": site.password},
    ):
        reply = c.post(
            API + "/login",
            headers=token,
            json={"email": OWNER, "password": site.password, **extra},
        )
        assert reply.status_code == 422 and site.password not in reply.text
    assert (
        c.post(
            API + "/login", headers=token, json={"email": OWNER, "password": "q" * 129}
        ).status_code
        == 422
    )
    assert (
        c.post(
            API + "/login", headers=token, json={"email": OWNER, "password": "q" * 9000}
        ).status_code
        == 413
    )
    bad = c.post(
        API + "/login",
        headers={**token, "content-type": "application/json"},
        content='{"password":"' + invalid + '",',
    )
    assert bad.status_code == 422 and invalid not in bad.text
    sign_in(c, site.password)
    secret = next(iter(c.cookies.values()))
    for item in (invalid, site.password, secret, token["X-CSRF-Token"], "$argon2id$"):
        assert item not in caplog.text
        assert item not in str(site.execute("SELECT * FROM auth_audit_events"))
        assert item not in str(site.execute("SELECT * FROM auth_rate_limits"))
        assert item not in c.get(API + "/sessions").text
    assert site.execute("select count(*) from auth_audit_events where success=0") == [
        (5,)
    ]


def test_secure_cookies_origin_and_production_fail_closed(
    site: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    from finance_app.auth.config import load_policy

    monkeypatch.setenv("FINANCE_ENV", "production")
    for value in (
        "",
        "http://example.org",
        "https://*.example.org",
        "https://example.org/x",
        "https://example.org/",
        "https://user@example.org",
        "https://example.org:443",
    ):
        monkeypatch.setenv("FINANCE_ORIGIN", value)
        with pytest.raises(RuntimeError):
            load_policy()
    origin = "https://fin.example.org"
    monkeypatch.setenv("FINANCE_ORIGIN", origin)
    app.state.auth_policy = load_policy()
    assert (
        site.client("http://fin.example.org")
        .get(API + "/csrf", headers={"X-Forwarded-Proto": "https"})
        .status_code
        == 400
    )
    assert site.client("https://localhost").get(API + "/csrf").status_code == 400
    secure = site.client(origin)
    for path in (
        "/docs",
        "/redoc",
        "/openapi.json",
        "/data/finance.db",
        "/backups/test.sqlite3",
    ):
        assert secure.get(path).status_code == 404
    denied = secure.post(
        API + "/login", headers={"Origin": "https://other.example.org"}
    )
    assert denied.status_code == 403
    for response in (secure.get("/api/v1/health"), denied, secure.get("/auth6-absent")):
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["strict-transport-security"] == "max-age=31536000"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert "camera=()" in response.headers["permissions-policy"]
        csp = response.headers["content-security-policy"].split("; ")
        assert {
            "default-src 'none'",
            "script-src 'self'",
            "frame-ancestors 'none'",
            "connect-src 'self'",
        } <= set(csp)
    before = secure.get(API + "/csrf")
    after = secure.post(
        API + "/login",
        json={"email": OWNER, "password": site.password},
        headers=csrf(secure),
    )
    assert after.status_code == 200, after.text
    for response in (before, after):
        for cookie in response.headers.get_list("set-cookie"):
            assert cookie.startswith("__Host-")
            assert all(
                flag.lower() in cookie.lower()
                for flag in ("HttpOnly", "Secure", "SameSite=Lax", "Path=/")
            )
            assert "domain=" not in cookie.lower()
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["x-frame-options"] == "DENY"
    assert secure.get(API + "/me").status_code == 200
    assert secure.post(API + "/logout", headers=csrf(secure)).status_code == 204
    assert not secure.cookies


def test_rate_limits_persist_and_canonicalize_email(site: Installation) -> None:
    client = site.client()
    challenge = csrf(client)
    for i in range(5):
        res = client.post(
            API + "/login",
            json={
                "email": OWNER.upper() if i % 2 else " " + OWNER + " ",
                "password": "bad",
            },
            headers={**challenge, "x-forwarded-for": f"192.0.2.{i}"},
        )
        assert res.status_code == 401
    engine_for(site.path).dispose()
    external = site.client(peer="192.0.2.77")
    limited = external.post(
        API + "/login",
        json={"email": OWNER, "password": site.password},
        headers=csrf(external),
    )
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) == 900
    assert site.execute(
        "select max(attempts) from auth_rate_limits where operation='login' and dimension='account'"
    ) == [(5,)]
    site.now += 901
    sign_in(client, site.password)
    assert not site.execute(
        "select * from auth_rate_limits where expires_at<=?", (site.now,)
    )


def test_reservation_under_parallel_requests_and_ip_spoofing(
    site: Installation,
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from sqlalchemy import text

    from finance_app.auth.limits import Bucket, reserve

    n = 10
    barrier = Barrier(n)

    def attempt(_: int) -> int:
        with Session(engine_for(site.path)) as db:
            barrier.wait(timeout=10)
            db.execute(text("BEGIN IMMEDIATE"))
            wait = reserve(db, "trial", site.now, [Bucket("account", "subject", 5)])
            db.commit()
            return wait

    with ThreadPoolExecutor(max_workers=n) as pool:
        assert sorted(pool.map(attempt, range(n))) == [0] * 5 + [900] * 5
    first = site.client()
    challenge = csrf(first)
    site.execute("update auth_rate_limits set attempts=60 where dimension='ip'")
    assert (
        site.client()
        .get(API + "/csrf", headers={"x-forwarded-for": "198.51.100.88"})
        .status_code
        == 429
    )
    assert site.client(peer="192.0.2.22").get(API + "/csrf").status_code == 200
    site.execute(
        "update auth_rate_limits set attempts=300 where dimension='global' and operation='pre'"
    )
    assert site.client(peer="192.0.2.33").get(API + "/csrf").status_code == 429
    assert first.get(API + "/csrf").json()["csrf_token"] == challenge["X-CSRF-Token"]


def test_concurrent_login_only_consumes_pre_session_once(site: Installation) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    seed = site.client()
    challenge = csrf(seed)
    shared = dict(seed.cookies)
    barrier = Barrier(2)

    def login(_: int) -> int:
        c = site.client()
        c.cookies.update(shared)
        barrier.wait(timeout=10)
        return c.post(
            API + "/login",
            headers=challenge,
            json={"email": OWNER, "password": site.password},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(login, range(2))) == [200, 403]
    assert site.execute("select count(*) from auth_sessions") == [(1,)]


def test_recent_auth_and_role_dependencies_are_server_side(site: Installation) -> None:
    from fastapi import Depends, FastAPI

    from finance_app.auth.middleware import security_headers

    probe = FastAPI()
    probe.state.auth_policy = Policy(None, 86400, 604800)
    probe.middleware("http")(security_headers)

    @probe.get(
        "/admin",
        dependencies=[
            Depends(sessions.require_admin),
            Depends(sessions.require_recent),
        ],
    )
    def authorized() -> dict[str, bool]:
        return {"ok": True}

    user_password = site.second()
    admin, member = site.client(), site.client()
    client = TestClient(probe, base_url=BASE)
    assert client.get("/admin").status_code == 401
    sign_in(member, user_password, "b@example.org")
    client.cookies.update(member.cookies)
    assert client.get("/admin").status_code == 403
    challenge = sign_in(admin, site.password)
    client.cookies.update(admin.cookies)
    assert client.get("/admin").status_code == 200
    site.now += 300
    assert client.get("/admin").status_code == 403
    assert (
        admin.post(
            API + "/reauthenticate", headers=challenge, json={"password": site.password}
        ).status_code
        == 204
    )
    client.cookies.update(admin.cookies)
    assert client.get("/admin").status_code == 200
    site.execute("UPDATE users SET role='user' where id=1")
    assert client.get("/admin").status_code == 403
    assert admin.get(API + "/me").json()["role"] == "user"


def test_rehash_weak_parameters_on_login_and_no_plaintext(site: Installation) -> None:
    from pwdlib.hashers.argon2 import Argon2Hasher

    weak = Argon2Hasher(time_cost=1, memory_cost=8192, parallelism=1).hash(
        site.password
    )
    site.execute("UPDATE users SET password_hash=?", (weak,))
    c = site.client()
    sign_in(c, site.password)
    stored = site.execute("SELECT password_hash FROM users")[0][0]
    assert (
        stored != weak
        and HASHER.verify(site.password, stored)
        and not HASHER.check_needs_rehash(stored)
    )
    assert site.password.encode() not in site.path.read_bytes()
    site.execute("UPDATE users SET password_hash='$argon2id$not-a-valid-hash'")
    other = site.client()
    assert (
        other.post(
            API + "/login",
            headers=csrf(other),
            json={"email": OWNER, "password": site.password},
        ).status_code
        == 401
    )


def test_only_authorized_verbs_with_json_and_bound_challenge(
    site: Installation,
) -> None:
    c = site.client()
    token = sign_in(c, site.password)
    denied = csrf(site.client())
    for path, body in (
        ("logout", None),
        ("logout-all", None),
        ("reauthenticate", {"password": site.password}),
        (
            "change-password",
            {
                "current_password": site.password,
                "new_password": secrets.token_urlsafe(22),
            },
        ),
    ):
        for forged in (denied, {}, {**token, "Origin": "http://localhost:5173"}):
            assert c.post(f"{API}/{path}", headers=forged, json=body).status_code == 403
        assert c.get(f"{API}/{path}").status_code in {
            404,
            405,
        }  # StaticFiles may handle unmatched GETs.
    assert c.get(API + "/me").status_code == 200
    assert c.get(API + "/me?debug=1").status_code == 400
    assert (
        c.get(
            API + "/me",
            headers={
                "cookie": "; ".join(
                    [f"{key}={value}" for key, value in c.cookies.items()] * 2
                )
            },
        ).status_code
        == 401
    )
    forged = site.client()
    forged.headers["authorization"] = "Bearer " + next(iter(c.cookies.values()))
    assert forged.get(API + "/me").status_code == 401
    for url in ("/register", "/reset-password"):
        assert API + url in app.openapi()["paths"]
        assert c.post(API + url, headers=token, json={}).status_code == 422
    for url in ("/bootstrap-owner", "/admin/users"):
        assert API + url not in app.openapi()["paths"]
        assert c.post(API + url, headers=token, json={}).status_code in {404, 405}


def test_old_session_cannot_act_during_password_verification(
    site: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    from finance_app.auth import service

    c, other = site.client(), site.client()
    token = sign_in(c, site.password)
    their_token = sign_in(other, site.password)
    original = service.verify

    def revoke_during_hash(password: str, encoded: str) -> bool:
        assert other.post(API + "/logout-all", headers=their_token).status_code == 204
        return original(password, encoded)

    monkeypatch.setattr(service, "verify", revoke_during_hash)
    assert (
        c.post(
            API + "/change-password",
            headers=token,
            json={
                "current_password": site.password,
                "new_password": secrets.token_urlsafe(18),
            },
        ).status_code
        == 401
    )
    assert HASHER.verify(
        site.password, site.execute("SELECT password_hash FROM users")[0][0]
    )
    assert not site.execute("SELECT id FROM auth_sessions WHERE revoked_at IS NULL")


def test_login_rejects_credentials_changed_during_hash(
    site: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    from finance_app.auth import service

    c = site.client()
    old = site.password
    replacement = HASHER.hash(secrets.token_urlsafe(26))
    original = service.verify

    def change_during_hash(password: str, encoded: str) -> bool:
        site.execute("UPDATE users SET password_hash=?", (replacement,))
        return original(password, encoded)

    monkeypatch.setattr(service, "verify", change_during_hash)
    response = c.post(
        API + "/login", headers=csrf(c), json={"email": OWNER, "password": old}
    )
    assert response.status_code == 401
    assert not site.execute("SELECT id FROM auth_sessions")


def test_concurrency_ceiling_rejects_excess_work_and_releases_slots(
    site: Installation,
) -> None:
    from finance_app.auth.passwords import hash_slot

    c = site.client()
    token = csrf(c)
    with hash_slot(), hash_slot():
        reply = c.post(
            API + "/login",
            json={"email": OWNER, "password": site.password},
            headers=token,
        )
        assert reply.status_code == 429 and reply.headers["retry-after"] == "2"
    sign_in(c, site.password)


def test_active_session_collection_and_expired_buckets(site: Installation) -> None:
    c = site.client()
    sign_in(c, site.password)
    site.now += 91 * 86400
    assert c.get(API + "/me").status_code == 401
    csrf(c)
    assert not site.execute("select * from auth_sessions")
    assert not site.execute("select * from auth_audit_events")
    assert not site.execute(
        "select * from auth_rate_limits where expires_at <=?", (site.now,)
    )


def test_password_confirmation_is_limited_across_sessions(site: Installation) -> None:
    first, second = site.client(), site.client()
    token = sign_in(first, site.password)
    another = sign_in(second, site.password)
    for _ in range(5):
        assert (
            first.post(
                API + "/reauthenticate", headers=token, json={"password": "bad"}
            ).status_code
            == 401
        )
    reply = second.post(
        API + "/change-password",
        headers=another,
        json={
            "current_password": site.password,
            "new_password": secrets.token_urlsafe(22),
        },
    )
    assert reply.status_code == 429
    assert second.get(API + "/me").status_code == 200
    site.now += 900
    assert (
        second.post(
            API + "/reauthenticate", headers=another, json={"password": site.password}
        ).status_code
        == 204
    )


def test_expiration_policy_limits_and_csrf_digest_tampering(
    site: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    from finance_app.auth.config import load_policy

    monkeypatch.setenv("FINANCE_SESSION_IDLE_SECONDS", "30")
    with pytest.raises(RuntimeError):
        load_policy()
    monkeypatch.setenv("FINANCE_SESSION_IDLE_SECONDS", "300")
    monkeypatch.setenv("FINANCE_SESSION_ABSOLUTE_SECONDS", "250")
    with pytest.raises(RuntimeError):
        load_policy()
    c = site.client()
    token = sign_in(c, site.password)
    site.execute("UPDATE auth_sessions SET csrf_hash=randomblob(32)")
    assert c.post(API + "/logout", headers=token).status_code == 403
    assert c.get(API + "/me").status_code == 200
    site.execute("UPDATE auth_sessions SET token_hash=randomblob(32)")
    assert c.get(API + "/me").status_code == 401


def test_deactivation_and_role_changes_revoke_without_revival(
    site: Installation,
) -> None:
    a, other = site.client(), site.client()
    sign_in(a, site.password)
    sign_in(other, site.password)
    for active in (False, True):
        with Session(engine_for(site.path)) as db, db.begin():
            user = db.get_one(User, 1)
            user.is_active = active
        assert a.get(API + "/me").status_code == 401
        assert other.get(API + "/me").status_code == 401
    assert not site.execute("SELECT id FROM auth_sessions WHERE revoked_at IS NULL")
    sign_in(a, site.password)
    with Session(engine_for(site.path)) as db, db.begin():
        user = db.get_one(User, 1)
        user.role = "user"
    assert a.get(API + "/me").status_code == 401


def test_change_password_requires_real_current_password_and_legacy_session_is_invalid(
    site: Installation,
) -> None:
    c = site.client()
    sign_in(c, site.password)
    site.execute("UPDATE users SET password_changed_at=?", (site.now + 1,))
    site.now += 1
    assert c.get(API + "/me").status_code == 401
    fresh = site.client()
    auth = sign_in(fresh, site.password)
    row = fresh.get(API + "/sessions").json()
    assert len(row) == 1 and row[0]["current"]
    assert (
        fresh.delete(API + "/sessions/" + row[0]["id"], headers=auth).status_code == 204
    )
    assert not fresh.cookies
    assert fresh.get(API + "/me").status_code == 401


@pytest.mark.parametrize(
    "operation",
    [
        "/logout",
        "/logout-all",
        "/reauthenticate",
        "/change-password",
        "/sessions/missing",
    ],
)
def test_no_csrf_on_unsafe_requests(site: Installation, operation: str) -> None:
    c = site.client()
    sign_in(c, site.password)
    method = "DELETE" if "sessions/" in operation else "POST"
    result = c.request(method, API + operation, json={})
    assert result.status_code == 403
    assert c.get(API + "/me").status_code == 200


def test_status_codes_do_not_reveal_secrets_on_database_failure(
    site: Installation,
) -> None:
    c = site.client()
    token = sign_in(c, site.password)
    site.execute("DROP TABLE auth_audit_events")
    res = c.post(API + "/logout", headers=token)
    assert (
        res.status_code == 503
        and "SQLite" not in res.text
        and "auth_audit" not in res.text
    )
    assert site.execute(
        "select count(*) from auth_sessions where revoked_at IS NULL"
    ) == [(1,)]


def test_maintenance_does_not_allow_auth_on_absent_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "absent.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(missing))
    c = TestClient(app, base_url=BASE)
    assert c.get(API + "/csrf").status_code == 503 and not missing.exists()


def test_expired_pre_session_forged_id_and_normalized_identity_do_not_switch_user(
    site: Installation,
) -> None:
    other_password = site.second()
    a = site.client()
    previous = site.client()
    token = csrf(previous)
    a_token = sign_in(a, site.password)
    a.cookies.update(previous.cookies)
    response = a.post(
        API + "/login",
        headers=token,
        json={"email": "b@example.org", "password": other_password},
    )
    assert response.status_code == 409
    assert a.get(API + "/me").json()["id"] == 1
    assert a.post(API + "/logout", headers=a_token).status_code == 204
    site.now += 600
    assert (
        a.post(
            API + "/login",
            headers=token,
            json={"email": "b@example.org", "password": other_password},
        ).status_code
        == 403
    )
    sign_in(a, other_password, "b@example.org")
    assert a.get(API + "/me").json()["id"] == 2
    assert a.get(API + "/sessions").json()[0]["current"]
    assert a.get("/api/v1/exports/transactions").status_code == 200


def test_inactive_account_cost_and_absent_account_cost_are_real_argon2(
    site: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    from finance_app.auth import service

    seen = []
    verify = service.verify

    def observe(password: str, encoded: str) -> bool:
        seen.append(encoded == service.DUMMY_HASH)
        return verify(password, encoded)

    monkeypatch.setattr(service, "verify", observe)
    c = site.client()
    for email in (OWNER, "nonexistent@example.org", OWNER):
        if len(seen) == 2:
            site.execute("UPDATE users SET is_active=0")
        res = c.post(
            API + "/login",
            headers=csrf(c),
            json={"email": email, "password": secrets.token_urlsafe(24)},
        )
        assert res.status_code == 401
    assert seen == [False, True, True]


def test_window_not_extended_and_collection_remains_bounded(site: Installation) -> None:
    c = site.client()
    challenge = csrf(c)
    for _ in range(5):
        res = c.post(
            API + "/login",
            headers=challenge,
            json={"email": OWNER, "password": "incorrect"},
        )
        assert res.status_code == 401
    site.now += 300
    reply = c.post(
        API + "/login",
        headers=challenge,
        json={"email": OWNER, "password": site.password},
    )
    assert reply.status_code == 429 and reply.headers["retry-after"] == "600"
    site.now += 600
    sign_in(c, site.password)
    assert len(site.execute("SELECT id FROM auth_sessions")) == 1


def test_password_policy_normalization_and_unicode_boundaries() -> None:
    from finance_app.auth.passwords import normalize_email, validate_password

    original = " Ana.Financas+Plano@EXAMPLE.org "
    assert normalize_email(original) == "ana.financas+plano@example.org"
    assert normalize_email("João@exemplo.org") == normalize_email(
        "JOA\u0303O@EXEMPLO.ORG"
    )
    assert normalize_email("F@EXÄMPLE.ORG") == "f@xn--exmple-cua.org"
    for invalid in (
        "aaa",
        "not@valid@domain",
        "x@bad..org",
        "a@_bad.org",
        "a@ex am ple.org",
    ):
        with pytest.raises(ValueError):
            normalize_email(invalid)
    for size in (15, 64, 128):
        validate_password("Á💻 " * (size // 3) + "A" * (size % 3))
    for size in (0, 14, 129):
        with pytest.raises(ValueError):
            validate_password("x" * size)


def test_unsafe_token_header_injection_and_multiple_origins(site: Installation) -> None:
    c = site.client()
    token = sign_in(c, site.password)
    auth = token["X-CSRF-Token"]
    for headers in (
        [("origin", BASE), ("origin", BASE), ("x-csrf-token", auth)],
        [("x-csrf-token", auth), ("x-csrf-token", auth)],
        [("x-csrf-token", auth), ("sec-fetch-site", "cross-site")],
    ):
        assert c.post(API + "/logout-all", headers=headers).status_code == 403
    assert c.get(API + "/me").status_code == 200


def test_cross_site_challenge_and_injected_values_are_not_cached(
    site: Installation,
) -> None:
    c = site.client()
    assert (
        c.get(API + "/csrf", headers={"sec-fetch-site": "cross-site"}).status_code
        == 403
    )
    assert c.get(API + "/csrf", headers={"origin": "null"}).status_code == 403
    assert not site.execute("SELECT token_hash FROM auth_pre_sessions")
    token = csrf(c)
    rejected = c.post(
        API + "/login",
        headers=token,
        json={"email": OWNER, "password": site.password, "display_name": "injetado"},
    )
    assert rejected.status_code == 422 and "injetado" not in rejected.text
    for reply in (
        rejected,
        c.get(API + "/me"),
        c.get(API + "/csrf", headers={"origin": "null"}),
    ):
        assert reply.headers["cache-control"] == "no-store"
        assert "access-control-allow-credentials" not in reply.headers


def test_financial_session_and_csrf_for_every_operation(
    site: Installation,
) -> None:
    import re

    c = site.client()
    sign_in(c, site.password)
    anonymous = site.client()
    count = 0
    for path, operations in app.openapi()["paths"].items():
        if path.startswith((API + "/", "/api/v1/admin/")) or path in {
            "/api/v1/health",
            "/health",
        }:
            continue
        target = re.sub(r"\{[^}]+\}", "1", path)
        for method in operations:
            assert anonymous.request(method, target, json={}).status_code == 401, (
                target,
                method,
            )
            if method != "get":
                assert c.request(method, target, json={}).status_code == 403, (
                    target,
                    method,
                )
            count += 1
    assert count == 40


def test_current_session_secret_rejected_in_url_cookie_id_and_logs(
    site: Installation,
) -> None:
    c = site.client()
    token = sign_in(c, site.password)
    value = next(iter(c.cookies.values()))
    other = site.client()
    assert other.get(API + "/me", params={"session": "forged"}).status_code == 400
    assert other.get(API + "/me").status_code == 401
    assert not c.get(API + "/me").headers.get("set-cookie")
    assert c.get(API + "/sessions").json()[0]["id"] != value
    assert c.delete(API + "/sessions/" + value, headers=token).status_code == 404
    assert c.get(API + "/me").status_code == 200


def test_authenticated_activity_never_extends_preexisting_configured_deadline(
    site: Installation,
) -> None:
    c = site.client()
    sign_in(c, site.password)
    app.state.auth_policy = Policy(None, 120, 300)
    site.now += 120
    assert c.get(API + "/me").status_code == 401


def test_synchronous_access_has_no_sqlite_writer_during_password_hash(
    site: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    from finance_app.auth import service

    original = service.verify
    observed = []

    def observe(password: str, encoded: str) -> bool:
        with closing(sqlite3.connect(site.path, timeout=0)) as db:
            db.execute("BEGIN IMMEDIATE")
            observed.append(True)
            db.rollback()
        return original(password, encoded)

    monkeypatch.setattr(service, "verify", observe)
    c = site.client()
    token = sign_in(c, site.password)
    assert (
        c.post(
            API + "/reauthenticate", headers=token, json={"password": site.password}
        ).status_code
        == 204
    )
    assert observed == [True, True]
