"""Password work runs without SQLite locks. Recheck credentials under the write lock."""

import secrets
from typing import Never

from fastapi import HTTPException, Request, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session, undefer

from finance_app.auth import sessions
from finance_app.auth.limits import (
    Bucket,
    cleanup,
    client_address,
    refund_success,
    reserve,
)
from finance_app.auth.models import AuthSession, PreSession, User
from finance_app.auth.passwords import (
    DUMMY_HASH,
    HASHER,
    hash_slot,
    normalize_email,
    validate_password,
    verify,
)
from finance_app.auth.revocation import invalidate_issued, replace_password
from finance_app.auth.sessions import (
    Profile,
    audit,
    authenticate,
    check_pre_session,
    clear_cookie,
    cookie_value,
    csrf_token,
    digest,
    issue_session,
    lookup,
    revoke_all,
    set_cookie,
)


def begin(db: Session) -> int:
    db.execute(text("BEGIN IMMEDIATE"))
    return sessions.now_utc()


def throttle(
    db: Session, request: Request, now: int, operation: str, subject: str | None = None
) -> None:
    buckets = [
        Bucket("ip", client_address(request), 60 if operation == "pre" else 30),
        Bucket("global", "*", 300 if operation == "pre" else 120),
    ]
    if subject is not None:
        buckets.append(Bucket("account", subject, 5))
    wait = reserve(db, operation, now, buckets)
    if wait:
        audit(db, "rate_limit", now, success=False)
        db.commit()
        raise HTTPException(
            429,
            "Muitas tentativas. Tente novamente mais tarde.",
            headers={"Retry-After": str(wait)},
        )
    cleanup(db, now)


def challenge(db: Session, request: Request, response: Response) -> str:
    now = sessions.now_utc()
    current = (
        sessions.authenticate(db, request, now)
        if request.headers.getlist("x-session-view")
        else lookup(db, request, now)
    )
    if current:
        return csrf_token(cookie_value(request))
    previous = cookie_value(request, anonymous=True)
    if previous:
        pre = db.get(PreSession, digest(previous))
        if pre and pre.expires_at > now:
            return csrf_token(previous)
    db.rollback()
    now = begin(db)
    throttle(db, request, now, "pre")
    secret = secrets.token_urlsafe(32)
    token = csrf_token(secret)
    db.add(
        PreSession(
            token_hash=digest(secret),
            csrf_hash=digest(token),
            expires_at=now + sessions.PRE_TTL,
        )
    )
    db.commit()
    set_cookie(request, response, secret, sessions.PRE_TTL, anonymous=True)
    return token


def failure(db: Session, event: str, now: int) -> Never:
    audit(db, event, now, success=False)
    db.commit()
    raise HTTPException(401, "Credenciais inválidas.")


def login(
    db: Session, request: Request, response: Response, email: str, password: str
) -> Profile:
    try:
        normalized = normalize_email(email)
    except ValueError:
        normalized = ""
    now = begin(db)
    check_pre_session(db, request, now)
    started = now
    throttle(db, request, now, "login", normalized)
    user = db.scalar(
        select(User)
        .where(User.normalized_email == normalized)
        .options(undefer(User.password_hash))
    )
    encoded = user.password_hash if user and user.is_active else DUMMY_HASH
    uid = user.id if user and user.is_active else None
    db.commit()
    with hash_slot():
        valid = verify(password, encoded)
        replacement = (
            HASHER.hash(password)
            if valid and uid and HASHER.check_needs_rehash(encoded)
            else None
        )
    now = begin(db)
    pre = check_pre_session(db, request, now)
    if not valid or uid is None:
        failure(db, "login", now)
    user = db.scalar(
        select(User)
        .where(
            User.id == uid,
            User.is_active.is_(True),
            User.normalized_email == normalized,
            User.password_hash == encoded,
        )
        .execution_options(populate_existing=True)
    )
    if user is None:
        failure(db, "login", now)
    existing = lookup(db, request, now)
    if existing:
        # Never allow an old pre-login challenge to switch a signed-in browser.
        raise HTTPException(409, "Encerre a sessão atual antes de entrar novamente.")
    refund_success(db, "login", normalized, started)
    db.delete(pre)
    if replacement:
        user.password_hash = replacement
    user.last_login_at = now
    secret, ttl = issue_session(db, request, user.id, now)
    audit(db, "login", now, user.id)
    result = Profile.model_validate(user)
    db.commit()
    clear_cookie(request, response, anonymous=True)
    set_cookie(request, response, secret, ttl)
    return result


def confirm_password(
    db: Session,
    request: Request,
    response: Response,
    password: str,
    new_password: str | None = None,
) -> None:
    now = begin(db)
    current = authenticate(db, request, now)
    uid = current.user.id
    started = now
    throttle(db, request, now, "confirm", str(uid))
    encoded = current.user.password_hash
    db.commit()
    with hash_slot():
        valid = verify(password, encoded)
        if valid and new_password is not None:
            try:
                validate_password(new_password)
            except ValueError as error:
                raise HTTPException(422, "Use de 15 a 128 caracteres.") from error
            if password == new_password:
                raise HTTPException(422, "Escolha uma senha diferente.")
        new_hash = (
            HASHER.hash(new_password) if valid and new_password is not None else None
        )
    now = begin(db)
    current = authenticate(db, request, now)
    if not valid or current.user.password_hash != encoded:
        failure(db, "confirm", now)
    refund_success(db, "confirm", str(uid), started)
    if new_hash:
        replace_password(db, current.user, new_hash, now)
        invalidate_issued(db, uid, now)
        audit(db, "change_password", now, uid)
        db.commit()
        clear_cookie(request, response)
    else:
        current.session.revoked_at = now
        secret, ttl = issue_session(
            db, request, uid, now, current.session.absolute_expires_at
        )
        audit(db, "reauthenticate", now, uid)
        db.commit()
        set_cookie(request, response, secret, ttl)


def logout(
    db: Session,
    request: Request,
    response: Response,
    *,
    everywhere: bool = False,
    session_id: str | None = None,
) -> None:
    now = begin(db)
    current = authenticate(db, request, now)
    user_id = current.user.id
    if everywhere:
        revoke_all(db, user_id, now)
        event = "logout_all"
        clear = True
    else:
        row = current.session
        if session_id is not None:
            target = db.scalar(
                select(AuthSession).where(
                    AuthSession.id == session_id,
                    AuthSession.user_id == user_id,
                    AuthSession.revoked_at.is_(None),
                    AuthSession.expires_at > now,
                )
            )
            if target is None:
                raise HTTPException(404, "Sessão não encontrada.")
            row = target
        row.revoked_at = now
        clear = row.id == current.session.id
        event = "revoke_session" if session_id is not None else "logout"
    audit(db, event, now, user_id)
    db.commit()
    if clear:
        clear_cookie(request, response)
