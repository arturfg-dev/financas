"""Security timestamps are Unix seconds in UTC."""

import time

from sqlalchemy import (
    CheckConstraint,
    Connection,
    ForeignKey,
    Index,
    String,
    event,
    inspect,
    text,
    update,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Mapper, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin','user')"),
        CheckConstraint("is_active IN (0,1)"),
        CheckConstraint("length(normalized_email) BETWEEN 3 AND 254"),
        CheckConstraint("length(trim(display_name)) BETWEEN 1 AND 100"),
        CheckConstraint("password_hash LIKE '$argon2id$%'"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    normalized_email: Mapped[str] = mapped_column(String(254), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(deferred=True)
    role: Mapped[str] = mapped_column(default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("1"))
    created_at: Mapped[int]
    updated_at: Mapped[int]
    last_login_at: Mapped[int | None]
    password_changed_at: Mapped[int]


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        CheckConstraint(
            "created_at <= last_seen_at AND last_seen_at <= expires_at AND expires_at <= absolute_expires_at"
        ),
        Index("ix_sessions_owner", "user_id", "revoked_at"),
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    csrf_hash: Mapped[bytes]
    created_at: Mapped[int]
    last_seen_at: Mapped[int]
    expires_at: Mapped[int] = mapped_column(index=True)
    absolute_expires_at: Mapped[int]
    revoked_at: Mapped[int | None]
    reauthenticated_at: Mapped[int | None]
    user_agent: Mapped[str | None] = mapped_column(String(256))


class Invitation(Base):
    __tablename__ = "user_invitations"
    __table_args__ = (
        CheckConstraint("expires_at > created_at"),
        CheckConstraint("(accepted_at IS NULL) = (accepted_by_user_id IS NULL)"),
        CheckConstraint(
            "accepted_at IS NULL OR (revoked_at IS NULL AND accepted_at < expires_at)"
        ),
        Index(
            "uq_pending_email",
            "normalized_email",
            unique=True,
            sqlite_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
        ),
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    email: Mapped[str]
    normalized_email: Mapped[str]
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    invited_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[int]
    expires_at: Mapped[int] = mapped_column(index=True)
    accepted_at: Mapped[int | None]
    revoked_at: Mapped[int | None]
    accepted_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class ResetToken(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        CheckConstraint("expires_at > created_at"),
        CheckConstraint(
            "used_at IS NULL OR (revoked_at IS NULL AND used_at < expires_at)"
        ),
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    issued_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    created_at: Mapped[int]
    expires_at: Mapped[int] = mapped_column(index=True)
    used_at: Mapped[int | None]
    revoked_at: Mapped[int | None]


class PreSession(Base):
    __tablename__ = "auth_pre_sessions"
    token_hash: Mapped[bytes] = mapped_column(primary_key=True)
    csrf_hash: Mapped[bytes]
    expires_at: Mapped[int] = mapped_column(index=True)


class RateLimit(Base):
    __tablename__ = "auth_rate_limits"
    __table_args__ = (CheckConstraint("attempts >= 0"),)
    operation: Mapped[str] = mapped_column(primary_key=True)
    dimension: Mapped[str] = mapped_column(primary_key=True)
    key_hash: Mapped[bytes] = mapped_column(primary_key=True)
    window_start: Mapped[int]
    attempts: Mapped[int]
    retry_at: Mapped[int | None]
    expires_at: Mapped[int] = mapped_column(index=True)


class AuditEvent(Base):
    __tablename__ = "auth_audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[int] = mapped_column(index=True)
    event: Mapped[str] = mapped_column(String(64))
    success: Mapped[bool]
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    target_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


@event.listens_for(User, "after_update")
def invalidate_access_on_change(
    mapper: Mapper[User], connection: Connection, user: User
) -> None:
    """A privilege or activation transition must not revive a previously issued cookie."""
    changed = inspect(user).attrs
    if not any(changed[field].history.has_changes() for field in ("is_active", "role")):
        return
    now = int(time.time())
    connection.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    connection.execute(
        update(Invitation)
        .where(
            Invitation.invited_by_user_id == user.id,
            Invitation.revoked_at.is_(None),
            Invitation.accepted_at.is_(None),
        )
        .values(revoked_at=now)
    )
    connection.execute(
        update(ResetToken)
        .where(
            (ResetToken.user_id == user.id) | (ResetToken.issued_by_user_id == user.id),
            ResetToken.revoked_at.is_(None),
            ResetToken.used_at.is_(None),
        )
        .values(revoked_at=now)
    )
