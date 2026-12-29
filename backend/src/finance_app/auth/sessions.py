"""Server-side authentication, synchronizer tokens and revocation."""

import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from finance_app.auth.config import Policy
from finance_app.auth.models import AuditEvent, AuthSession, PreSession, User
from finance_app.database import database_path, get_session

PRE_TTL = 600
TOUCH_INTERVAL = 300
REAUTH_TTL = 300


def identity_database(db: Annotated[Session, Depends(get_session)]) -> Session:
    if not database_path().is_file():
        raise HTTPException(503, "Autenticação indisponível.")
    return db


DB = Annotated[Session, Depends(identity_database)]


def now_utc() -> int:
    return int(time.time())


def digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("ascii")).digest()


def csrf_token(secret: str) -> str:
    # A stable, domain-separated challenge for tabs sharing the same HttpOnly cookie.
    return hmac.digest(secret.encode("ascii"), b"finance-csrf-v1", "sha256").hex()


def cookie_name(request: Request, *, anonymous: bool = False) -> str:
    prefix = "__Host-" if request.url.scheme == "https" else ""
    return prefix + ("finance_pre" if anonymous else "finance_session")


def cookie_value(request: Request, *, anonymous: bool = False) -> str:
    name = cookie_name(request, anonymous=anonymous)
    values = [
        pair.partition("=")[2]
        for line in request.headers.getlist("cookie")
        for pair in line.split(";")
        if pair.strip().partition("=")[0] == name
    ]
    if len(values) != 1 or not re.fullmatch("[a-zA-Z0-9_-]{43}", values[0]):
        return ""
    return values[0]


def set_cookie(
    request: Request,
    response: Response,
    secret: str,
    ttl: int,
    *,
    anonymous: bool = False,
) -> None:
    response.set_cookie(
        cookie_name(request, anonymous=anonymous),
        secret,
        max_age=ttl,
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_cookie(
    request: Request, response: Response, *, anonymous: bool = False
) -> None:
    response.delete_cookie(
        cookie_name(request, anonymous=anonymous),
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="lax",
        path="/",
    )


def check_csrf(request: Request, expected: bytes) -> None:
    tokens = request.headers.getlist("x-csrf-token")
    if (
        len(tokens) != 1
        or not re.fullmatch("[0-9a-f]{64}", tokens[0])
        or not secrets.compare_digest(digest(tokens[0]), expected)
    ):
        raise HTTPException(403, "Confirmação de origem inválida.")


def check_pre_session(db: Session, request: Request, now: int) -> PreSession:
    pre = db.get(PreSession, digest(cookie_value(request, anonymous=True)))
    if pre is None or now >= pre.expires_at:
        raise HTTPException(403, "Recarregue a identificação de origem.")
    check_csrf(request, pre.csrf_hash)
    return pre


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    display_name: str
    role: Literal["admin", "user"]


@dataclass(frozen=True)
class Identity:
    user: User
    session: AuthSession


def audit(
    db: Session,
    event: str,
    now: int,
    actor: int | None = None,
    *,
    success: bool = True,
    target: int | None = None,
) -> None:
    db.add(
        AuditEvent(
            occurred_at=now,
            event=event,
            success=success,
            actor_id=actor,
            target_id=target,
        )
    )


def lookup(db: Session, request: Request, now: int) -> Identity | None:
    secret = cookie_value(request)
    if not secret:
        return None
    row = db.execute(
        select(AuthSession, User)
        .join(User, User.id == AuthSession.user_id)
        .where(
            AuthSession.token_hash == digest(secret),
            AuthSession.revoked_at.is_(None),
            AuthSession.created_at <= now,
            AuthSession.expires_at > now,
            AuthSession.absolute_expires_at > now,
            User.is_active.is_(True),
            User.password_changed_at <= AuthSession.created_at,
        )
        .execution_options(populate_existing=True)
    ).first()
    if row is None:
        return None
    policy: Policy = request.app.state.auth_policy
    active = row[0]
    if (
        now < active.last_seen_at
        or now >= active.last_seen_at + policy.idle
        or now >= active.created_at + policy.absolute
    ):
        return None
    return Identity(row[1], row[0])


def pin_document(request: Request, active: AuthSession) -> None:
    policy: Policy = request.app.state.auth_policy
    request.state.session_view = active.id
    request.state.session_until = min(
        active.expires_at,
        active.absolute_expires_at,
        active.last_seen_at + policy.idle,
        active.created_at + policy.absolute,
    )


def authenticate(db: Session, request: Request, now: int) -> Identity:
    current = lookup(db, request, now)
    if current is None:
        raise HTTPException(401, "Sessão inválida ou expirada.")
    # A tab can outlive its HttpOnly cookie. Compare the public device ID before
    # any operation so the stale document cannot request the next owner's data.
    if request.headers.getlist("x-session-view") not in ([], [current.session.id]):
        raise HTTPException(401, "A sessão mudou neste navegador.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        check_csrf(request, current.session.csrf_hash)
    if db.info.setdefault("user_id", current.user.id) != current.user.id:
        raise HTTPException(401, "Sessão inválida ou expirada.")
    pin_document(request, current.session)
    return current


def current_user(request: Request, db: DB) -> Identity:
    """Short snapshot; acquire a writer only for an infrequent activity renewal."""
    now = now_utc()
    current = authenticate(db, request, now)
    policy: Policy = request.app.state.auth_policy
    interval = min(TOUCH_INTERVAL, policy.idle // 4)
    if request.headers.get("x-session-check") == "passive":
        return current
    if now - current.session.last_seen_at >= interval:
        db.rollback()
        db.execute(text("BEGIN IMMEDIATE"))
        now = now_utc()
        current = authenticate(db, request, now)
        if now - current.session.last_seen_at >= interval:
            current.session.last_seen_at = now
            current.session.expires_at = min(
                now + policy.idle,
                current.session.absolute_expires_at,
                current.session.created_at + policy.absolute,
            )
        db.commit()
    pin_document(request, current.session)
    return current


Current = Annotated[Identity, Depends(current_user)]


def require_admin(current: Current) -> Identity:
    if current.user.role != "admin":
        raise HTTPException(403, "Acesso restrito.")
    return current


def require_recent(current: Current) -> Identity:
    return check_recent(current, now_utc())


def check_recent(current: Identity, now: int) -> Identity:
    at = current.session.reauthenticated_at
    if at is None or not 0 <= now - at < REAUTH_TTL:
        raise HTTPException(403, "Confirme sua senha novamente.")
    return current


def issue_session(
    db: Session, request: Request, user_id: int, now: int, absolute: int | None = None
) -> tuple[str, int]:
    policy: Policy = request.app.state.auth_policy
    deadline = absolute if absolute is not None else now + policy.absolute
    secret = secrets.token_urlsafe(32)
    agent = request.headers.get("user-agent", "")
    family = next(
        (
            name
            for name in ("Firefox", "Edg", "Chrome", "Safari")
            if name + "/" in agent
        ),
        "Outro",
    )
    request.state.session_view = secrets.token_urlsafe(18)
    request.state.session_until = min(now + policy.idle, deadline)
    db.add(
        AuthSession(
            id=request.state.session_view,
            user_id=user_id,
            token_hash=digest(secret),
            csrf_hash=digest(csrf_token(secret)),
            created_at=now,
            last_seen_at=now,
            expires_at=min(now + policy.idle, deadline),
            absolute_expires_at=deadline,
            reauthenticated_at=now,
            user_agent=family,
        )
    )
    return secret, deadline - now


def revoke_all(db: Session, user_id: int, now: int) -> None:
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
