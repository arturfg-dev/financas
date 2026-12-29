import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from owner_fixture import prepare_owner
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from finance_app.database import create_database_engine
from finance_app.main import app


def test_health_and_host_validation() -> None:
    client = TestClient(app, base_url="http://localhost")
    for route in ("/health", "/api/v1/health"):
        assert client.get(route).json() == {"status": "ok"}
    assert client.get("/health", headers={"host": "example.com"}).status_code == 400


def test_foreign_keys_on_each_connection(tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "test.db")
    with engine.begin() as first:
        first.execute(text("CREATE TABLE parent (id INTEGER PRIMARY KEY)"))
        first.execute(
            text("CREATE TABLE child (parent_id INTEGER REFERENCES parent(id))")
        )
    with engine.connect() as first, engine.connect() as second:
        for connection in (first, second):
            assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
            assert connection.execute(text("PRAGMA busy_timeout")).scalar_one() == 5000
            with pytest.raises(IntegrityError):
                connection.execute(text("INSERT INTO child VALUES (42)"))
            connection.rollback()
    engine.dispose()


def test_initial_migration_preserves_existing_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "test.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(path))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0001"], check=True)
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE existing_data (value TEXT)")
        connection.execute("INSERT INTO existing_data VALUES ('preserve')")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0003"], check=True)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO accounts (name, kind, opening_balance_minor, opening_balance_date, is_archived) "
            "VALUES ('Conta sintética', 'cash', 123, '2020-01-01', 0)"
        )
    for _ in range(2):
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0006"], check=True)
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone() == ("0006",)
        assert connection.execute(
            "SELECT opening_balance_minor, is_restricted FROM accounts"
        ).fetchone() == (123, 0)
        assert connection.execute("SELECT value FROM existing_data").fetchone() == (
            "preserve",
        )


def test_0006_backups_preserves_financial_history_and_reserves_deleted_receipts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "legacy.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(path))
    command = [sys.executable, "-m", "alembic", "upgrade"]
    subprocess.run([*command, "0005"], check=True)
    with sqlite3.connect(path) as connection:
        connection.execute(
            """INSERT INTO accounts (id, name, kind, opening_balance_minor, opening_balance_date, is_archived)
            VALUES (1, 'Conta sintética', 'cash', 100000, '2020-01-01', 0)"""
        )
        connection.execute(
            """INSERT INTO transactions
            (id, kind, description, amount_minor, currency, account_id, payment_method,
             transaction_date, settlement_date, status)
            VALUES (7, 'expense', 'Item sintético', 123, 'BRL', 1, 'pix',
                    '2024-01-01', '2024-01-01', 'settled')"""
        )
        # A transaction deleted before the migration can still appear in a receipt.
        connection.execute(
            """INSERT INTO planning_scenarios
            (id, name, description, amount_minor, purchase_date, horizon_months, installment_count,
             down_payment_minor, account_id, payment_method, alert_threshold_minor,
             converted_date, converted_transaction_ids)
            VALUES (3, 'Hipótese', 'Compra sintética', 123, '2024-01-01', 3, 1, 0, 1,
                    'pix', 0, '2024-01-02', '[42]')"""
        )
    subprocess.run([*command, "0006"], check=True)
    subprocess.run([*command, "0006"], check=True)
    backups = list((tmp_path / "backups").glob("financas-*.sqlite3"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as before, sqlite3.connect(path) as after:
        assert before.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0005",
        )
        assert after.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0006",
        )
        for database in (before, after):
            assert database.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert not database.execute("PRAGMA foreign_key_check").fetchall()
        for table in (
            "accounts",
            "transactions",
            "planning_scenarios",
            "recurring_occurrences",
        ):
            assert (
                before.execute(f"SELECT * FROM {table}").fetchall()
                == after.execute(f"SELECT * FROM {table}").fetchall()
            )
        assert dict(
            after.execute("SELECT entity,last_id FROM financial_id_counters")
        ) == {
            "transactions": 42,
            "planning_scenarios": 3,
        }
    monkeypatch.setenv("FINANCE_DB_PATH", str(tmp_path / "upgraded.db"))
    client = prepare_owner(path)
    response = client.post(
        "/api/v1/transactions",
        json={
            "kind": "income",
            "amount_minor": 1,
            "account_id": 1,
            "description": "Sintético",
            "payment_method": "pix",
            "status": "pending",
            "transaction_date": "2024-01-03",
        },
    )
    assert response.status_code == 201
    assert response.json()["id"] == 43
    assert client.get("/api/v1/accounts").json()[0]["balance_minor"] == "99877"


def test_0006_aborts_if_safety_copy_cannot_be_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "legacy.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(path))
    command = [sys.executable, "-m", "alembic", "upgrade"]
    subprocess.run([*command, "0005"], check=True)
    (tmp_path / "backups").write_text("bloqueio sintético", encoding="utf-8")
    run = subprocess.run([*command, "0006"], capture_output=True, check=False)
    assert run.returncode != 0
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone() == ("0005",)
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE name = 'financial_id_counters'"
            ).fetchone()
            is None
        )
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
