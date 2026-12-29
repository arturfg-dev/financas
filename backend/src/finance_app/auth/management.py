"""Identity administration and anonymous, invitation-only account activation."""

import secrets
import unicodedata
from typing import Annotated, Never

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from finance_app.auth import grants, service, sessions
from finance_app.auth.limits import Bucket, reserve
from finance_app.auth.models import AuditEvent, Invitation, ResetToken, User
from finance_app.auth.passwords import normalize_email
from finance_app.auth.revocation import invalidate_resets
from finance_app.auth.sessions import DB, Profile, audit, digest

router = APIRouter(prefix="/api/v1", tags=["identity"])
admin = APIRouter(prefix="/admin", tags=["administration"])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Recipient(Input):
    email: str = Field(min_length=3, max_length=320)


class Grant(Input):
    token: SecretStr = Field(min_length=1, max_length=128)


class InvitationProof(Grant, Recipient):
    pass


class Registration(InvitationProof):
    display_name: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=15, max_length=128)


class Reset(Grant):
    new_password: SecretStr = Field(min_length=15, max_length=128)


class Delivery(BaseModel):
    id: str
    link: str = Field(repr=False)
    expires_at: int


class UserView(Profile):
    is_active: bool
    created_at: int
    last_login_at: int | None


class InviteView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    invited_by_user_id: int
    created_at: int
    expires_at: int
    accepted_at: int | None
    revoked_at: int | None


class EventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    occurred_at: int
    event: str
    success: bool
    actor_id: int | None
    target_id: int | None


def refuse(
    db: Session, now: int, event: str, actor: int, code: int, message: str
) -> Never:
    # Persist denials in a short transaction. Avoid upgrading a stale read
    # snapshot and cap the volume a single unprivileged session can generate.
    if event in {"admin_denied", "admin_reauth_required"}:
        db.rollback()
        now = service.begin(db)
        if reserve(
            db,
            "admin_denial",
            now,
            [Bucket("account", str(actor), 30), Bucket("global", "*", 120)],
        ):
            db.commit()
            raise HTTPException(code, message)
    audit(db, event, now, actor, success=False)
    db.commit()
    raise HTTPException(code, message)


def administrator(
    request: Request, db: DB, _identity: sessions.Current
) -> sessions.Identity:
    # The activity refresh may commit. Check role, CSRF and session again within
    # the snapshot that will perform the read or serialize the protected mutation.
    db.rollback()
    if request.method == "GET":
        db.execute(text("BEGIN"))
        now = sessions.now_utc()
    else:
        now = service.begin(db)
    current = sessions.authenticate(db, request, now)
    if current.user.role != "admin":
        refuse(db, now, "admin_denied", current.user.id, 403, "Acesso restrito.")
    if request.method != "GET":
        confirm_authority(db, current, now)
    return current


def confirm_authority(db: Session, current: sessions.Identity, now: int) -> None:
    try:
        sessions.check_recent(current, now)
    except HTTPException:
        refuse(
            db,
            now,
            "admin_reauth_required",
            current.user.id,
            403,
            "Confirme sua senha novamente.",
        )


Admin = Annotated[sessions.Identity, Depends(administrator)]
PageSize = Annotated[int, Query(ge=1, le=100)]
UserKey = Annotated[int, Path(gt=0, le=9223372036854775807)]


def delivery(
    request: Request, key: str, secret: str, uid: str, expires: int
) -> Delivery:
    origin = request.app.state.auth_policy.origin or str(request.base_url).rstrip("/")
    return Delivery(id=uid, link=f"{origin}/#{key}={secret}", expires_at=expires)


@admin.get("/users")
def users(
    current: Admin, db: DB, limit: PageSize = 50, after: Annotated[int, Query(ge=0)] = 0
) -> list[UserView]:
    rows = db.scalars(
        select(User).where(User.id > after).order_by(User.id).limit(limit)
    )
    return [UserView.model_validate(row) for row in rows]


@admin.get("/invitations")
def invitations(
    current: Admin,
    db: DB,
    limit: PageSize = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[InviteView]:
    rows = db.scalars(
        select(Invitation)
        .order_by(Invitation.created_at.desc(), Invitation.id)
        .offset(offset)
        .limit(limit)
    )
    return [InviteView.model_validate(row) for row in rows]


@admin.post("/invitations", status_code=201)
def invite(payload: Recipient, request: Request, current: Admin, db: DB) -> Delivery:
    now = sessions.now_utc()
    actor = current.user.id
    service.throttle(db, request, now, "issue_invite", str(actor))
    email = unicodedata.normalize("NFC", payload.email.strip())
    try:
        normalized = normalize_email(email)
    except ValueError:
        refuse(db, now, "invitation_created", actor, 422, "Confira o e-mail.")
    if db.scalar(select(User.id).where(User.normalized_email == normalized)):
        refuse(
            db,
            now,
            "invitation_created",
            actor,
            409,
            "Já existe uma conta com este e-mail.",
        )
    db.execute(
        update(Invitation)
        .where(
            Invitation.normalized_email == normalized,
            Invitation.revoked_at.is_(None),
            Invitation.accepted_at.is_(None),
        )
        .values(revoked_at=now)
    )
    secret = grants.new_secret()
    row = Invitation(
        id=secrets.token_urlsafe(18),
        email=email,
        normalized_email=normalized,
        invited_by_user_id=actor,
        created_at=now,
        expires_at=now + grants.INVITATION_SECONDS,
        token_hash=digest(secret),
    )
    db.add(row)
    audit(db, "invitation_created", now, actor)
    result = delivery(request, "invite", secret, row.id, row.expires_at)
    db.commit()
    return result


@admin.delete("/invitations/{invitation_id}", status_code=204)
def cancel(
    invitation_id: Annotated[str, Path(max_length=64)], current: Admin, db: DB
) -> None:
    now = sessions.now_utc()
    row = db.get(Invitation, invitation_id)
    if row is None or row.revoked_at is not None or row.accepted_at is not None:
        refuse(
            db, now, "invitation_revoked", current.user.id, 404, "Convite indisponível."
        )
    row.revoked_at = now
    audit(db, "invitation_revoked", now, current.user.id)
    db.commit()


def target_user(
    db: Session, current: sessions.Identity, user_id: int, now: int
) -> User:
    user = db.get(User, user_id)
    if user is None:
        refuse(db, now, "admin_target", current.user.id, 404, "Conta indisponível.")
    return user


@admin.post("/users/{user_id}/disable", status_code=204)
def disable(user_id: UserKey, current: Admin, db: DB) -> None:
    set_active(user_id, False, current, db)


@admin.post("/users/{user_id}/enable", status_code=204)
def enable(user_id: UserKey, current: Admin, db: DB) -> None:
    set_active(user_id, True, current, db)


def set_active(
    user_id: int, active: bool, current: sessions.Identity, db: Session
) -> None:
    now = sessions.now_utc()
    user = target_user(db, current, user_id, now)
    event = "user_enabled" if active else "user_disabled"
    if not active and user.role == "admin" and user.is_active:
        other = db.scalar(
            select(User.id)
            .where(User.role == "admin", User.is_active.is_(True), User.id != user.id)
            .limit(1)
        )
        if other is None:
            refuse(
                db, now, event, current.user.id, 409, "Mantenha um administrador ativo."
            )
    if user.is_active != active:
        user.is_active = active
        user.updated_at = now
    audit(db, event, now, current.user.id, target=user.id)
    db.commit()


@admin.post("/users/{user_id}/revoke-sessions", status_code=204)
def end_sessions(user_id: UserKey, current: Admin, db: DB) -> None:
    now = sessions.now_utc()
    user = target_user(db, current, user_id, now)
    sessions.revoke_all(db, user.id, now)
    audit(db, "admin_revoke_sessions", now, current.user.id, target=user.id)
    db.commit()


@admin.post("/users/{user_id}/password-reset", status_code=201)
def issue_reset(user_id: UserKey, request: Request, current: Admin, db: DB) -> Delivery:
    now = sessions.now_utc()
    actor = current.user.id
    service.throttle(db, request, now, "issue_reset", str(user_id))
    user = target_user(db, current, user_id, now)
    if not user.is_active or user.role != "user":
        refuse(
            db,
            now,
            "password_reset_issued",
            actor,
            409,
            "Recuperação assistida indisponível.",
        )
    invalidate_resets(db, user.id, now)
    secret = grants.new_secret()
    row = ResetToken(
        id=secrets.token_urlsafe(18),
        token_hash=digest(secret),
        user_id=user.id,
        issued_by_user_id=actor,
        created_at=now,
        expires_at=now + grants.RESET_SECONDS,
    )
    db.add(row)
    audit(db, "password_reset_issued", now, actor, target=user.id)
    result = delivery(request, "reset", secret, row.id, row.expires_at)
    db.commit()
    return result


@admin.get("/audit-events")
def events(
    current: Admin, db: DB, limit: PageSize = 50, before: int | None = None
) -> list[EventView]:
    confirm_authority(db, current, sessions.now_utc())
    query = select(AuditEvent)
    if before is not None:
        query = query.where(AuditEvent.id < before)
    return [
        EventView.model_validate(row)
        for row in db.scalars(query.order_by(AuditEvent.id.desc()).limit(limit))
    ]


@router.post("/auth/validate-invitation", status_code=204)
def validate(payload: InvitationProof, request: Request, db: DB) -> None:
    grants.reserve_invite(
        db,
        request,
        payload.token.get_secret_value(),
        payload.email,
        "validate_invitation",
    )


@router.post("/auth/register", status_code=201)
def register(
    payload: Registration, request: Request, response: Response, db: DB
) -> None:
    grants.register(
        db,
        request,
        response,
        payload.token.get_secret_value(),
        payload.email,
        payload.display_name,
        payload.password.get_secret_value(),
    )


@router.post("/auth/reset-password", status_code=204)
def reset(payload: Reset, request: Request, response: Response, db: DB) -> None:
    grants.reset_password(
        db,
        request,
        response,
        payload.token.get_secret_value(),
        payload.new_password.get_secret_value(),
    )


router.include_router(admin)
