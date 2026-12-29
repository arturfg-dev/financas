"""Authenticate again inside the same SQLite snapshot as the financial operation."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from finance_app.auth import sessions


def financial_session(
    request: Request, db: sessions.DB, _current: sessions.Current
) -> Session:
    # Activity renewal may have committed. Lock before checking references on writes.
    db.rollback()
    db.execute(
        text("BEGIN" if request.method in {"GET", "HEAD"} else "BEGIN IMMEDIATE")
    )
    sessions.authenticate(db, request, sessions.now_utc())
    return db


SessionDep = Annotated[Session, Depends(financial_session)]
