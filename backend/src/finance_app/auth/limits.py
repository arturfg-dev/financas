"""Reserve an attempt before expensive work. BEGIN IMMEDIATE serializes reservations."""

import hashlib
from dataclasses import dataclass
from ipaddress import ip_address

from fastapi import Request
from sqlalchemy import text, update
from sqlalchemy.orm import Session

from finance_app.auth.models import (
    AuditEvent,
    AuthSession,
    Invitation,
    PreSession,
    RateLimit,
    ResetToken,
)

WINDOW = 900
RETENTION = 90 * 86400


@dataclass(frozen=True)
class Bucket:
    dimension: str
    value: str
    maximum: int


def client_address(request: Request) -> str:
    # Use only the direct peer. Uvicorn must run with --no-proxy-headers.
    try:
        address = ip_address(request.client.host if request.client else "")
        if address.version == 6:
            return address.exploded[:19]
        return str(address)
    except ValueError:
        return "unknown"


def reserve(db: Session, operation: str, now: int, buckets: list[Bucket]) -> int:
    """Return seconds until the first blocked bucket resets, without extending it."""
    for bucket in buckets:
        key = hashlib.sha256(bucket.value.encode()).digest()
        limit = db.get(RateLimit, (operation, bucket.dimension, key))
        if limit is None:
            limit = RateLimit(
                operation=operation,
                dimension=bucket.dimension,
                key_hash=key,
                attempts=0,
                window_start=now,
                expires_at=now + WINDOW,
            )
            db.add(limit)
        elif limit.expires_at <= now:
            limit.window_start = now
            limit.attempts = 0
            limit.retry_at = None
            limit.expires_at = now + WINDOW
        if limit.attempts >= bucket.maximum:
            return limit.expires_at - now
        limit.attempts += 1
        if limit.attempts == bucket.maximum:
            limit.retry_at = limit.expires_at
    return 0


def refund_success(db: Session, operation: str, subject: str, started: int) -> None:
    """Release only this reservation, keeping failures and concurrent work counted."""
    db.execute(
        update(RateLimit)
        .where(
            RateLimit.operation == operation,
            RateLimit.dimension == "account",
            RateLimit.key_hash == hashlib.sha256(subject.encode()).digest(),
            RateLimit.window_start <= started,
            RateLimit.expires_at > started,
            RateLimit.attempts > 0,
        )
        .values(attempts=RateLimit.attempts - 1, retry_at=None)
    )


def cleanup(db: Session, now: int) -> None:
    # Indexed, bounded batches to keep SQLite write transactions short.
    for model, column, before in (
        (RateLimit, RateLimit.expires_at, now),
        (PreSession, PreSession.expires_at, now),
        (AuthSession, AuthSession.expires_at, now - 86400),
        (AuditEvent, AuditEvent.occurred_at, now - RETENTION),
        (Invitation, Invitation.expires_at, now - RETENTION),
        (ResetToken, ResetToken.expires_at, now - 86400),
    ):
        name = model.__tablename__
        db.execute(
            text(
                f"DELETE FROM {name} WHERE rowid IN (SELECT rowid FROM {name} WHERE {column.key} <= :before LIMIT 100)"
            ),
            {"before": before},
        )
