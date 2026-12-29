import os
import sqlite3
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.orm import Session

from finance_app.ownership import assign_owner, scope_reads

DEFAULT_DB_PATH = Path(__file__).resolve().parents[3] / "data" / "finance.db"


def create_database_engine(path: Path) -> Engine:
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"timeout": 5},
        hide_parameters=True,
    )

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection: sqlite3.Connection, _record: object) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA trusted_schema=OFF")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def database_path() -> Path:
    return Path(os.environ.get("FINANCE_DB_PATH", str(DEFAULT_DB_PATH)))


@lru_cache(maxsize=8)
def engine_for(path: Path) -> Engine:
    return create_database_engine(path)


event.listen(Session, "do_orm_execute", scope_reads)
event.listen(Session, "before_flush", assign_owner)


def get_session() -> Iterator[Session]:
    with Session(engine_for(database_path())) as session:
        yield session
