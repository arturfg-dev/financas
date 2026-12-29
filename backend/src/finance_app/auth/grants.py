"""Single-use grants. The server never derives a delivery origin from a Host header."""

import re
import secrets
from typing import Never

from fastapi import HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from finance_app.auth import service, sessions
from finance_app.auth.bootstrap import registration_fields
from finance_app.auth.defaults import initialize_preferences
from finance_app.auth.models import Invitation, ResetToken, User
from finance_app.auth.passwords import (
    HASHER,
    hash_slot,
    normalize_email,
    validate_password,
)
from finance_app.auth.revocation import replace_password
from finance_app.auth.sessions import audit, digest

INVITATION_SECONDS = 48 * 3600
RESET_SECONDS = 30 * 60


def reject_grant(db: Session, operation: str, now: int) -> Never:
    audit(db, operation, now, success=False)
    db.commit()
    raise HTTPException(400, "Link inválido ou expirado.")


def grant_digest(token: str) -> bytes:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token):
        return b""
    return digest(token)


def valid_invitation(
    db: Session, secret: bytes, normalized: str, now: int, operation: str
) -> Invitation:
    invite = db.scalar(
        select(Invitation)
        .join(User, User.id == Invitation.invited_by_user_id)
        .where(
            Invitation.token_hash == secret,
            Invitation.normalized_email == normalized,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.created_at <= now,
            Invitation.expires_at > now,
            User.role == "admin",
            User.is_active.is_(True),
        )
        .execution_options(populate_existing=True)
    )
    if (
        not secret
        or invite is None
        or db.scalar(select(User.id).where(User.normalized_email == normalized))
        is not None
    ):
        reject_grant(db, operation, now)
    return invite


def valid_reset(db: Session, secret: bytes, now: int) -> ResetToken:
    reset = db.scalar(
        select(ResetToken)
        .join(User, User.id == ResetToken.issued_by_user_id)
        .where(
            ResetToken.token_hash == secret,
            ResetToken.used_at.is_(None),
            ResetToken.revoked_at.is_(None),
            ResetToken.created_at <= now,
            ResetToken.expires_at > now,
            User.role == "admin",
            User.is_active.is_(True),
        )
        .execution_options(populate_existing=True)
    )
    if not secret or reset is None:
        reject_grant(db, "password_reset", now)
    return reset


def anonymous_request(db: Session, request: Request, now: int) -> None:
    sessions.check_pre_session(db, request, now)
    if sessions.lookup(db, request, now):
        raise HTTPException(409, "Encerre a sessão primeiro.")


def reserve_invite(
    db: Session, request: Request, token: str, email: str, operation: str
) -> tuple[bytes, str]:
    now = service.begin(db)
    anonymous_request(db, request, now)
    try:
        normalized = normalize_email(email)
    except ValueError:
        normalized = ""
    secret = grant_digest(token)
    service.throttle(db, request, now, operation, secret.hex())
    valid_invitation(db, secret, normalized, now, operation)
    if operation == "validate_invitation":
        audit(db, operation, now)
    db.commit()
    return secret, normalized


def finish(db: Session, request: Request, response: Response, now: int) -> None:
    db.delete(sessions.check_pre_session(db, request, now))
    db.commit()
    sessions.clear_cookie(request, response, anonymous=True)


def register(
    db: Session,
    request: Request,
    response: Response,
    token: str,
    email: str,
    name: str,
    password: str,
) -> None:
    secret, normalized = reserve_invite(db, request, token, email, "register")
    try:
        fields = registration_fields(email, name)
        validate_password(password)
    except ValueError as exc:
        raise HTTPException(422, "Confira os dados do cadastro.") from exc
    with hash_slot():
        encoded = HASHER.hash(password)
    now = service.begin(db)
    anonymous_request(db, request, now)
    invitation = valid_invitation(db, secret, normalized, now, "register")
    user = User(
        **fields,
        role="user",
        password_hash=encoded,
        created_at=now,
        updated_at=now,
        password_changed_at=now,
    )
    db.add(user)
    db.flush()
    # Registration runs only without a logged-in principal. Bind the fresh ID
    # before adding the personal settings and initial catalog in this transaction.
    db.info["user_id"] = user.id
    initialize_preferences(db, user.id)
    invitation.accepted_by_user_id = user.id
    invitation.accepted_at = now
    audit(db, "invitation_accepted", now, user.id, target=user.id)
    finish(db, request, response, now)


def reset_password(
    db: Session, request: Request, response: Response, token: str, password: str
) -> None:
    secret = grant_digest(token)
    now = service.begin(db)
    anonymous_request(db, request, now)
    service.throttle(db, request, now, "password_reset", secret.hex())
    valid_reset(db, secret, now)
    db.commit()
    try:
        validate_password(password)
    except ValueError as exc:
        raise HTTPException(422, "Confira a senha.") from exc
    with hash_slot():
        encoded = HASHER.hash(password)
    now = service.begin(db)
    anonymous_request(db, request, now)
    reset = valid_reset(db, secret, now)
    user = db.get(User, reset.user_id)
    if user is None or not user.is_active or user.role != "user":
        reject_grant(db, "password_reset", now)
    reset.used_at = now
    db.flush()
    replace_password(db, user, encoded, now)
    audit(db, "password_reset", now, target=user.id)
    finish(db, request, response, now)


def new_secret() -> str:
    return secrets.token_urlsafe(32)
