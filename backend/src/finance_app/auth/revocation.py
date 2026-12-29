"""Invalidate outstanding authority inside the caller's credential transaction."""

from sqlalchemy import update
from sqlalchemy.orm import Session

from finance_app.auth.models import Invitation, ResetToken, User
from finance_app.auth.sessions import revoke_all


def invalidate_resets(db: Session, uid: int, now: int) -> None:
    db.execute(
        update(ResetToken)
        .where(
            ResetToken.user_id == uid,
            ResetToken.used_at.is_(None),
            ResetToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )


def replace_password(db: Session, user: User, encoded: str, now: int) -> None:
    user.password_hash = encoded
    user.password_changed_at = user.updated_at = now
    revoke_all(db, user.id, now)
    invalidate_resets(db, user.id, now)


def invalidate_issued(db: Session, actor: int, now: int) -> None:
    db.execute(
        update(Invitation)
        .where(
            Invitation.invited_by_user_id == actor,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.execute(
        update(ResetToken)
        .where(
            ResetToken.issued_by_user_id == actor,
            ResetToken.used_at.is_(None),
            ResetToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
