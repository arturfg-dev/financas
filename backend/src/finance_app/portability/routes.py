import sqlite3
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, HTTPException
from starlette.responses import StreamingResponse

from finance_app.accounts import today
from finance_app.database import database_path
from finance_app.financial import SessionDep
from finance_app.portability.backup import read_database
from finance_app.portability.export import create_csv, csv_chunks

router = APIRouter(prefix="/api/v1", tags=["portability"])
diagnostics = APIRouter()

PRIVATE_HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


@router.get("/exports/transactions")
def export_transactions(session: SessionDep) -> StreamingResponse:
    output = create_csv(session)
    session.commit()
    filename = f"financas-transacoes-{today():%Y-%m-%d}.csv"
    return StreamingResponse(
        csv_chunks(output),
        media_type="text/csv",
        headers={
            **PRIVATE_HEADERS,
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@diagnostics.get("/api/v1/ready", include_in_schema=False)
def readiness() -> dict[str, Literal["ok"]]:
    try:
        with closing(read_database(database_path())) as connection:
            configured = connection.execute(
                """SELECT 1 WHERE (SELECT version_num FROM alembic_version)='0007'
                   AND EXISTS (SELECT 1 FROM users WHERE role='admin' AND is_active=1)
                   AND NOT EXISTS (SELECT 1 FROM users u LEFT JOIN user_settings s
                                   ON s.user_id=u.id WHERE s.id IS NULL)"""
            ).fetchone()
    except (OSError, sqlite3.Error) as error:
        raise HTTPException(503, "Banco indisponível.") from error
    if not configured:
        raise HTTPException(503, "Banco indisponível.")
    return {"status": "ok"}
