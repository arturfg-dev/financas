"""Authentication API. The opaque credential travels only in Set-Cookie."""

from typing import Annotated

from fastapi import APIRouter, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select

from finance_app.auth import service, sessions
from finance_app.auth.models import AuthSession
from finance_app.auth.sessions import DB, Current, Profile


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    password: SecretStr = Field(min_length=1, max_length=128)


class Login(Credentials):
    email: str = Field(min_length=1, max_length=320)


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    current_password: SecretStr = Field(min_length=1, max_length=128)
    new_password: SecretStr = Field(min_length=15, max_length=128)


class SessionView(BaseModel):
    id: str
    current: bool
    created_at: int
    last_seen_at: int
    expires_at: int
    absolute_expires_at: int
    user_agent: str | None


class Challenge(BaseModel):
    csrf_token: str


router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.get("/csrf")
def csrf(request: Request, response: Response, db: DB) -> Challenge:
    return Challenge(csrf_token=service.challenge(db, request, response))


@router.post("/login")
def login(payload: Login, request: Request, response: Response, db: DB) -> Profile:
    return service.login(
        db, request, response, payload.email, payload.password.get_secret_value()
    )


@router.get("/me")
def me(current: Current) -> Profile:
    return Profile.model_validate(current.user)


@router.get("/sessions")
def list_sessions(current: Current, db: DB) -> list[SessionView]:
    now = sessions.now_utc()
    rows = db.scalars(
        select(AuthSession)
        .where(
            AuthSession.user_id == current.user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
            AuthSession.absolute_expires_at > now,
            AuthSession.created_at >= current.user.password_changed_at,
            AuthSession.created_at <= now,
        )
        .order_by(AuthSession.last_seen_at.desc(), AuthSession.id)
    )
    return [
        SessionView(
            id=row.id,
            current=row.id == current.session.id,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            expires_at=row.expires_at,
            absolute_expires_at=row.absolute_expires_at,
            user_agent=row.user_agent,
        )
        for row in rows
    ]


@router.post("/reauthenticate", status_code=204)
def reauthenticate(
    payload: Credentials, request: Request, response: Response, db: DB
) -> None:
    service.confirm_password(db, request, response, payload.password.get_secret_value())


@router.post("/change-password", status_code=204)
def change_password(
    payload: PasswordChange, request: Request, response: Response, db: DB
) -> None:
    service.confirm_password(
        db,
        request,
        response,
        payload.current_password.get_secret_value(),
        payload.new_password.get_secret_value(),
    )


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DB) -> None:
    service.logout(db, request, response)


@router.post("/logout-all", status_code=204)
def logout_all(request: Request, response: Response, db: DB) -> None:
    service.logout(db, request, response, everywhere=True)


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(
    session_id: Annotated[str, Path(max_length=64)],
    request: Request,
    response: Response,
    db: DB,
) -> None:
    service.logout(db, request, response, session_id=session_id)
