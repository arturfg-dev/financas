"""AUTH-1: real migrations, SQLite constraints and offline fail-closed behaviour."""

import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from pwdlib.hashers.argon2 import Argon2Hasher
from sqlalchemy.exc import IntegrityError as SQLIntegrityError
from sqlalchemy.orm import Session

from alembic import command
from finance_app.auth.bootstrap import (
    bootstrap_owner,
    maintenance_lock,
)
from finance_app.auth.defaults import initialize_preferences
from finance_app.database import create_database_engine
from finance_app.main import app
from finance_app.portability.backup import restore_database, validate_restore_source

EMAIL = "Owner+Test@Example.org"


def stage(target: Path, source: Path | None = None) -> Path | None:
    return bootstrap_owner(
        target, source, EMAIL, "Titular sintético", secrets.token_urlsafe(32)
    )


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    return db


def legacy(path: Path, version: str = "0006") -> None:
    cfg = Config("alembic.ini")
    cfg.attributes["staging_path"] = path
    command.upgrade(cfg, "0005")
    with closing(connect(path)) as db, db:
        db.executescript("""
            UPDATE user_settings SET main_income_day=31, income_day_mode='fixed', main_income_amount_minor=135790;
            UPDATE categories SET name='Categoria sintética', is_archived=1 WHERE id=1;
            INSERT INTO accounts (id,name,kind,opening_balance_minor,opening_balance_date,is_archived)
                VALUES(10,'Conta','cash',100000,'2024-01-01',0);
            INSERT INTO transactions(id,kind,description,amount_minor,currency,account_id,payment_method,transaction_date,settlement_date,status)
              VALUES (5,'income','Renda',4500,'BRL',10,'pix','2024-01-06','2024-01-06','settled'),
                     (6,'investment_contribution','Aporte',2000,'BRL',10,'pix','2024-01-06','2024-01-06','settled'),
                     (7,'investment_withdrawal','Resgate',1200,'BRL',10,'pix','2024-02-01','2024-02-01','settled'),
                     (8,'expense','Compra',123,'BRL',10,'pix','2024-02-03',NULL,'pending');
            INSERT INTO credit_cards VALUES(3,'Cartão',10,20,500000,0);
            INSERT INTO credit_card_invoices VALUES(4,3,'2024-03-01','2024-03-10','2024-03-20');
            INSERT INTO installment_plans VALUES(5,3,'Plano', '2024-03-01',301,1,1);
            INSERT INTO card_installments VALUES(6,5,4,1,301,0);
            INSERT INTO credit_card_invoice_payments VALUES(7,4,10,200,'2024-03-11');
            INSERT INTO invoice_payment_allocations VALUES(7,6,200);
            INSERT INTO recurring_rules VALUES(8,'income','Renda',4500,10,NULL,NULL,'pix',
                '2024-01-06','2024-01-06','monthly',NULL,6,'active',0,0,1);
            INSERT INTO recurring_occurrences VALUES(9,8,'2024-01-06',5,NULL,'confirmed');
            INSERT INTO planning_scenarios
                (id,name,description,amount_minor,purchase_date,horizon_months,installment_count,
                 down_payment_minor,account_id,payment_method,alert_threshold_minor,converted_date,converted_transaction_ids)
                VALUES (10,'Cenário','Compra',123,'2024-02-03',3,1,0,10,'pix',0,'2024-02-03','[8]'),
                       (11,'Excluído','Apagado',999,'2024-02-03',3,1,0,10,'pix',0,'2024-02-03','[42]');
        """)
    if version == "0006":
        command.upgrade(cfg, "0006")


def totals(db: sqlite3.Connection) -> list[tuple]:
    return db.execute("""SELECT substr(transaction_date,1,7),kind,status,sum(amount_minor)
                         FROM transactions GROUP BY 1,2,3 ORDER BY 1,2,3""").fetchall()


@pytest.mark.parametrize("version", ["0005", "0006"])
def test_snapshot_preserves_every_financial_value_and_history(
    tmp_path: Path, version: str
) -> None:
    original = tmp_path / "before.db"
    target = tmp_path / "after.db"
    legacy(original, version)
    snapshot = original.read_bytes()
    backup = stage(target, original)
    assert backup and backup.stat().st_mode & 0o777 == 0o600
    assert original.read_bytes() == snapshot
    assert target.stat().st_mode & 0o777 == 0o600
    validate_restore_source(backup)
    with closing(connect(backup)) as before, closing(connect(target)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0007",
        )
        for (table,) in before.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT IN ('alembic_version','financial_id_counters')"
        ):
            columns = [row[1] for row in before.execute(f"PRAGMA table_info({table})")]
            target_columns = [
                "legacy_transaction_ids" if col == "converted_transaction_ids" else col
                for col in columns
            ]
            assert (
                before.execute(
                    f"SELECT {','.join(columns)} FROM {table} ORDER BY 1,2"
                ).fetchall()
                == db.execute(
                    f"SELECT {','.join(target_columns)} FROM {table} WHERE user_id=1 ORDER BY 1,2"
                ).fetchall()
            )
        assert totals(before) == totals(db)
        for connection in (before, db):
            assert (
                connection.execute("""SELECT opening_balance_minor +
              (SELECT sum(CASE WHEN kind IN ('income','investment_withdrawal') THEN amount_minor ELSE -amount_minor END) FROM transactions WHERE status='settled')
              - (SELECT sum(amount_minor) FROM credit_card_invoice_payments) FROM accounts""").fetchone()
                == (103500,)
            )
            assert connection.execute(
                """SELECT sum(amount_minor) FROM card_installments WHERE cancelled=0"""
            ).fetchone() == (301,)
            assert connection.execute(
                "SELECT sum(amount_minor) FROM invoice_payment_allocations"
            ).fetchone() == (200,)
        assert db.execute(
            "SELECT historical_transaction_id,transaction_id FROM planning_conversion_transactions ORDER BY scenario_id"
        ).fetchall() == [(8, 8), (42, None)]
        assert dict(db.execute("SELECT entity,last_id FROM financial_id_counters")) == {
            "transactions": 42,
            "planning_scenarios": 11,
        }
        db.execute("DELETE FROM transactions WHERE id=5")
        assert db.execute(
            "SELECT state,user_id,transaction_id FROM recurring_occurrences"
        ).fetchone() == ("cancelled", 1, None)
        db.execute("DELETE FROM transactions WHERE id=8")
        assert db.execute(
            "SELECT historical_transaction_id,transaction_id FROM planning_conversion_transactions WHERE scenario_id=10"
        ).fetchone() == (8, None)
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "UPDATE planning_conversion_transactions SET transaction_id=42 WHERE scenario_id=11"
            )
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE financial_id_counters SET last_id=0")
        db.execute("DELETE FROM planning_scenarios WHERE id=10")
        assert db.execute(
            "SELECT count(*) FROM planning_conversion_transactions"
        ).fetchone() == (1,)


def test_owner_defaults_cross_owner_sql_and_recovery(tmp_path: Path) -> None:
    target = tmp_path / "new.db"
    secret = secrets.token_urlsafe(25)
    bootstrap_owner(target, None, EMAIL, "Titular sintético", secret)
    with closing(connect(target)) as db, db:
        normalized, password_hash = db.execute(
            "SELECT normalized_email,password_hash FROM users"
        ).fetchone()
        assert normalized == EMAIL.casefold()
        assert Argon2Hasher().verify(secret, password_hash)
        assert secret.encode() not in target.read_bytes()
        db.execute("""INSERT INTO users(email,normalized_email,display_name,password_hash,created_at,updated_at,password_changed_at)
                 SELECT 'b@example.org','b@example.org','Pessoa B',password_hash,created_at,updated_at,password_changed_at FROM users""")
        assert db.execute("SELECT role FROM users WHERE id=2").fetchone() == ("user",)
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE users SET normalized_email=? WHERE id=2", (normalized,))
        db.execute("UPDATE categories SET name='Personalizada' WHERE id=1")
    engine = create_database_engine(target)
    with Session(engine, info={"user_id": 2}) as session, session.begin():
        initialize_preferences(session, 2)
    engine.dispose()
    with closing(connect(target)) as db, db:
        assert db.execute(
            "SELECT user_id,count(*) FROM categories GROUP BY user_id"
        ).fetchall() == [(1, 15), (2, 15)]
        assert db.execute(
            "SELECT count(*) FROM categories WHERE user_id=2 AND name='Personalizada'"
        ).fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM user_settings").fetchone() == (2,)
        for user in (1, 2):
            db.execute(
                "INSERT INTO accounts(name,kind,opening_balance_date,is_archived,user_id) VALUES('Conta','cash','2024-01-01',0,?)",
                (user,),
            )
        for sql in (
            "UPDATE user_settings SET user_id=1 WHERE user_id=2",
            "UPDATE accounts SET user_id=2 WHERE id=1",
            "INSERT INTO transactions(id,kind,description,amount_minor,currency,account_id,destination_account_id,payment_method,transaction_date,status,user_id) VALUES(1,'transfer','T',1,'BRL',1,2,'pix','2024-01-01','pending',1)",
            "INSERT INTO transactions(id,kind,description,amount_minor,currency,account_id,category_id,payment_method,transaction_date,status,user_id) VALUES(1,'expense','T',1,'BRL',1,16,'pix','2024-01-01','pending',1)",
            "INSERT INTO credit_cards(name,closing_day,due_day,is_archived) VALUES('C',1,2,0)",
        ):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql)
        db.execute("DELETE FROM accounts WHERE id=2")
        db.execute(
            "INSERT INTO accounts(name,kind,opening_balance_date,is_archived,user_id) VALUES('Conta','cash','2024-01-01',0,2)"
        )
        assert db.execute("SELECT id FROM accounts WHERE user_id=2").fetchone() == (3,)
        db.execute(
            "INSERT INTO auth_pre_sessions VALUES(randomblob(32),randomblob(32),100)"
        )
    restored = tmp_path / "restored.db"
    restore_database(target, restored)
    with closing(connect(restored)) as db:
        assert db.execute("SELECT count(*) FROM auth_pre_sessions").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM accounts").fetchone() == (2,)
    with pytest.raises(ValueError):
        stage(target)
    with pytest.raises(ValueError):
        stage(tmp_path / "repeat.db", target)
    with maintenance_lock(tmp_path), pytest.raises(ValueError):
        stage(tmp_path / "concurrent.db")


def test_anonymous_denied_and_backup_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "isolated.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(path))
    client = TestClient(
        app, base_url="http://localhost", headers={"origin": "http://localhost"}
    )
    assert client.get("/api/v1/ready").status_code == 503
    assert not path.exists()
    stage(path)
    assert client.get("/api/v1/ready").status_code == 200
    for route in (
        "accounts",
        "settings",
        "exports/transactions",
        "planning/scenarios",
        "dashboard",
    ):
        assert client.get("/api/v1/" + route).status_code == 401
    assert client.post("/api/v1/backups").status_code in (404, 405)
    assert not (tmp_path / "backups").exists()


@pytest.mark.parametrize("receipt", ["[true]", "[7]", "[0]", "[8,8]", "{}", "[99]"])
def test_invalid_or_ambiguous_receipts_never_publish(
    tmp_path: Path, receipt: str
) -> None:
    source = tmp_path / "legacy.db"
    legacy(source)
    with closing(connect(source)) as db, db:
        db.execute(
            "UPDATE planning_scenarios SET converted_transaction_ids=? WHERE id=10",
            (receipt,),
        )
    snapshot = source.read_bytes()
    target = tmp_path / "after.db"
    with pytest.raises((ValueError, RuntimeError, SQLIntegrityError)):
        stage(target, source)
    assert source.read_bytes() == snapshot
    assert not target.exists()
    assert not list(tmp_path.glob(".bootstrap-*"))


def test_every_domain_reference_is_scoped_and_credit_matches(tmp_path: Path) -> None:
    source = tmp_path / "credit.db"
    legacy(source)
    target = tmp_path / "owned.db"
    stage(target, source)
    with closing(connect(target)) as db, db:
        owned = {
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
            if any(
                column[1] == "user_id"
                for column in db.execute(f"PRAGMA table_info({row[0]})")
            )
        }
        scoped = 0
        for table in owned:
            refs = db.execute(f"PRAGMA foreign_key_list({table})").fetchall()
            for fk, seq, parent, column, remote, *_ in refs:
                if parent in owned and seq == 0:
                    assert column == remote == "user_id"
                    assert any(ref[0] == fk and ref[1] > 0 for ref in refs)
                    scoped += 1
        assert scoped == 23
        db.executescript("""
            INSERT INTO users(email,normalized_email,display_name,password_hash,created_at,updated_at,password_changed_at)
              SELECT 'b@example.org','b@example.org','B',password_hash,created_at,updated_at,password_changed_at FROM users;
            INSERT INTO credit_cards VALUES(4,'B',10,20,500000,0,2),(5,'Outro',10,20,500000,0,1);
            INSERT INTO credit_card_invoices VALUES(5,4,'2024-03-01','2024-03-10','2024-03-20',2),
                 (6,5,'2024-03-01','2024-03-10','2024-03-20',1);
            INSERT INTO credit_card_invoice_payments VALUES(8,6,10,30,'2024-03-12',1);
        """)
        for sql in (
            "UPDATE installment_plans SET card_id=4 WHERE id=5",
            "UPDATE card_installments SET invoice_id=5 WHERE id=6",
            "UPDATE card_installments SET invoice_id=6 WHERE id=6",
            "INSERT INTO credit_card_invoice_payments VALUES(9,5,10,20,'2024-03-12',1)",
            "INSERT INTO invoice_payment_allocations VALUES(8,6,30,6,1)",
            "UPDATE recurring_rules SET card_id=4,account_id=NULL,kind='expense',payment_method='credit' WHERE id=8",
            "UPDATE planning_scenarios SET card_id=4 WHERE id=10",
            "UPDATE transactions SET user_id=2 WHERE id=8",
            "UPDATE planning_conversion_transactions SET user_id=2 WHERE scenario_id=10",
            "UPDATE planning_conversion_transactions SET historical_transaction_id=99 WHERE scenario_id=11",
        ):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_consistent_legacy_and_migrated_reports(tmp_path: Path) -> None:
    from datetime import date

    from finance_app.accounts import Account, account_balance_at
    from finance_app.dashboard import get_dashboard
    from finance_app.planning.projection import project
    from finance_app.portability.export import create_csv

    source = tmp_path / "representative.db"
    legacy(source)
    target = tmp_path / "after.db"
    stage(target, source)

    # Temporary compatibility views on a separate synthetic snapshot allow the same
    # calculators to read 0006, without adding any ownership columns to its file.
    def reports(path: Path, old: bool) -> list[object]:
        engine = create_database_engine(path)
        results: list[object] = []
        with engine.connect() as conn:
            if old:
                for (table,) in conn.exec_driver_sql(
                    "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).all():
                    extra = {
                        "card_installments": ", (SELECT card_id FROM main.installment_plans WHERE id=x.plan_id) AS card_id",
                        "invoice_payment_allocations": ", (SELECT invoice_id FROM main.credit_card_invoice_payments WHERE id=x.payment_id) AS invoice_id",
                    }.get(table, "")
                    conn.exec_driver_sql(
                        f"CREATE TEMP VIEW {table} AS SELECT x.*,1 AS user_id {extra} FROM main.{table} x"
                    )
                conn.commit()
            with Session(conn, info={"user_id": 1}) as session:
                for month in (None, 1, 2, 3):
                    results.append(get_dashboard(session, 2024, month).model_dump())
                    session.rollback()
                acc = session.get_one(Account, 10)
                results.append(account_balance_at(acc, session, date(2024, 4, 1)))
                for horizon in (3, 6, 12):
                    results.append(
                        project(session, date(2024, 2, 10), horizon, 0).model_dump()
                    )
                with create_csv(session) as output:
                    output.seek(0)
                    results.append(output.read())
        engine.dispose()
        return results

    assert reports(source, True) == reports(target, False)


def test_corrupt_legacy_rejected_without_output(tmp_path: Path) -> None:
    source = tmp_path / "original.db"
    legacy(source)
    with closing(connect(source)) as db, db:
        db.execute("INSERT INTO credit_cards VALUES(4,'B',10,20,500000,0)")
        db.execute("UPDATE installment_plans SET card_id=4")
    snapshot = source.read_bytes()
    target = tmp_path / "unpublished.db"
    with pytest.raises(SQLIntegrityError):
        stage(target, source)
    assert not target.exists()
    assert source.read_bytes() == snapshot
    backup = next((tmp_path / "backups").glob("*.sqlite3"))
    restored = tmp_path / "recovered.db"
    restore_database(backup, restored)
    with closing(connect(restored)) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0006",
        )
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_no_unattended_claim_even_on_fresh_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "legacy.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(source))
    cfg = Config("alembic.ini")
    with pytest.raises(RuntimeError):
        command.upgrade(cfg, "head")
    assert not source.exists()
    legacy(source)
    original = source.read_bytes()
    with pytest.raises(RuntimeError):
        command.upgrade(cfg, "head")
    assert source.read_bytes() == original


def test_bootstrap_rejects_weak_credentials_and_offline_failures(
    tmp_path: Path,
) -> None:
    from finance_app.auth.bootstrap import owner_credentials

    for email, password in (
        (EMAIL, secrets.token_hex(5)),
        (EMAIL, secrets.token_hex(65)),
        ("broken", secrets.token_hex(20)),
    ):
        with pytest.raises(ValueError):
            owner_credentials(email, "Sintético", password)
    source = tmp_path / "legacy.db"
    legacy(source)
    snapshot = source.read_bytes()
    target = tmp_path / "after.db"
    directory = tmp_path / "backups"
    for item in directory.glob("*.sqlite3"):
        item.unlink()
    directory.rmdir()
    directory.write_text("bloqueio sintético")
    with pytest.raises(OSError):
        stage(target, source)
    assert source.read_bytes() == snapshot
    assert not target.exists()


def test_live_receipt_with_order_and_down_payment(tmp_path: Path) -> None:
    source = tmp_path / "receipt.db"
    legacy(source)
    target = tmp_path / "copy.db"
    with closing(connect(source)) as db, db:
        db.execute("""UPDATE planning_scenarios SET amount_minor=101,down_payment_minor=10,installment_count=2,
            converted_transaction_ids='[8, 9, 10]' WHERE id=10""")
        db.execute(
            "UPDATE transactions SET amount_minor=10,description='Compra · Entrada' WHERE id=8"
        )
        db.executemany(
            """INSERT INTO transactions(id,kind,description,amount_minor,currency,account_id,payment_method,transaction_date,status)
                 VALUES(?,'expense',?,?,'BRL',10,'pix','2024-03-01','pending')""",
            [(9, "Compra · 1/2", 46), (10, "Compra · 2/2", 45)],
        )
    stage(target, source)
    with closing(connect(target)) as db, db:
        assert db.execute(
            "SELECT transaction_id FROM planning_conversion_transactions WHERE scenario_id=10 ORDER BY position"
        ).fetchall() == [(8,), (9,), (10,)]
        db.execute("DELETE FROM transactions WHERE id=9")
        assert db.execute(
            "SELECT historical_transaction_id,transaction_id FROM planning_conversion_transactions WHERE scenario_id=10 ORDER BY position"
        ).fetchall() == [(8, 8), (9, None), (10, 10)]
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "UPDATE planning_conversion_transactions SET transaction_id=9 WHERE historical_transaction_id=9"
            )
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "INSERT INTO transactions(id,kind,description,amount_minor,currency,account_id,payment_method,transaction_date,status,user_id) VALUES(9,'expense','T',1,'BRL',10,'pix','2024-01-01','pending',1)"
            )


def test_model_metadata_matches_sqlite_and_preserves_checks(tmp_path: Path) -> None:
    from finance_app.accounts import Account
    from finance_app.ownership import Base

    source = tmp_path / "legacy.db"
    legacy(source)
    target = tmp_path / "owned.db"
    stage(target, source)
    with closing(connect(source)) as old, closing(connect(target)) as db:
        actual = {
            name
            for (name,) in db.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT IN ('alembic_version','sqlite_sequence')"
            )
        }
        assert actual == set(Base.metadata.tables)
        for name, table in Base.metadata.tables.items():
            assert set(table.c.keys()) == {
                r[1] for r in db.execute(f"PRAGMA table_info({name})")
            }
            db_fks = {
                (parent, local, remote)
                for _, _, parent, local, remote, *_ in db.execute(
                    f"PRAGMA foreign_key_list({name})"
                )
            }
            assert db_fks == {
                (fk.column.table.name, fk.parent.name, fk.column.name)
                for fk in table.foreign_keys
            }
            if name in ("financial_id_counters", "user_settings"):
                continue
            for row in old.execute(
                "SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (name,)
            ):
                checks = [
                    line.strip().rstrip(",")
                    for line in row[0].splitlines()
                    if line.strip().startswith("CHECK")
                ]
                schema = db.execute(
                    "SELECT sql FROM sqlite_schema WHERE name=?", (name,)
                ).fetchone()[0]
                assert all(check in schema for check in checks)
        assert db.execute(
            "SELECT count(*) FROM sqlite_schema WHERE name LIKE 'legacy_%'"
        ).fetchone() == (0,)
    engine = create_database_engine(target)
    for info, owner in (({}, 1), ({"user_id": 1}, 2)):
        with Session(engine, info=info) as session, pytest.raises(ValueError):
            session.add(Account(user_id=owner))
            session.flush()
    engine.dispose()


def test_wal_snapshot_and_restore_do_not_reactivate_security_state(
    tmp_path: Path,
) -> None:
    original = tmp_path / "old.db"
    legacy(original)
    with closing(connect(original)) as old, old:
        assert old.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        old.execute("UPDATE categories SET name='WAL' WHERE id=1")
    target = tmp_path / "multi.db"
    stage(target, original)
    with closing(connect(target)) as db, db:
        assert db.execute("SELECT name FROM categories WHERE id=1").fetchone() == (
            "WAL",
        )
        db.execute(
            "INSERT INTO auth_sessions(id,user_id,token_hash,csrf_hash,created_at,last_seen_at,expires_at,absolute_expires_at) VALUES('x',1,randomblob(32),randomblob(32),1,2,3,4)"
        )
        db.execute(
            "INSERT INTO user_invitations(id,email,normalized_email,token_hash,invited_by_user_id,created_at,expires_at) VALUES('i','a@example.org','a@example.org',randomblob(32),1,1,2)"
        )
        db.execute(
            "INSERT INTO password_reset_tokens(id,user_id,issued_by_user_id,token_hash,created_at,expires_at) VALUES('r',1,1,randomblob(32),1,2)"
        )
    restored = tmp_path / "recovered.db"
    restore_database(target, restored)
    with closing(connect(restored)) as db:
        for table in ("auth_sessions", "user_invitations", "password_reset_tokens"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM users").fetchone() == (1,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_all_business_operations_fail_closed_with_valid_payload_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import re

    path = tmp_path / "standalone.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(path))
    client = TestClient(
        app, base_url="http://localhost", headers={"origin": "http://localhost"}
    )
    count = 0
    for route, methods in app.openapi()["paths"].items():
        if route.startswith(("/api/v1/auth/", "/api/v1/admin/")) or route in {
            "/api/v1/health",
            "/health",
        }:
            continue
        path_for_test = re.sub(r"\{[^}]+\}", "1", route)
        for method in methods:
            response = client.request(method, path_for_test, json={})
            assert response.status_code == 503, (route, method)
            assert response.headers["cache-control"] == "no-store"
            count += 1
    assert count == 40
    assert not path.exists()


def test_rollback_on_inconsistent_counters_and_legacy_rejection(tmp_path: Path) -> None:
    source = tmp_path / "ledger.db"
    legacy(source)
    with closing(connect(source)) as db, db:
        db.execute("DELETE FROM financial_id_counters WHERE entity='transactions'")
    target = tmp_path / "blocked.db"
    with pytest.raises(RuntimeError):
        stage(target, source)
    assert not target.exists()
    with closing(connect(source)) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0006",
        )


def test_defaults_use_original_catalog_and_no_duplicate_preferences(
    tmp_path: Path,
) -> None:
    from finance_app.settings import Settings

    target = tmp_path / "installation.db"
    stage(target)
    engine = create_database_engine(target)
    with (
        Session(engine, info={"user_id": 1}) as session,
        pytest.raises(SQLIntegrityError),
    ):
        session.add(Settings(user_id=1))
        session.flush()
    engine.dispose()
    with closing(connect(target)) as db, db:
        db.execute("""INSERT INTO users(email,normalized_email,display_name,password_hash,created_at,updated_at,password_changed_at)
                 SELECT 'new@example.org','new@example.org','Pessoa B',password_hash,created_at,updated_at,password_changed_at FROM users""")
    engine = create_database_engine(target)
    with Session(engine, info={"user_id": 2}) as session, session.begin():
        initialize_preferences(session, 2)
    engine.dispose()
    with closing(connect(target)) as db:
        for table in ("categories", "user_settings"):
            cols = ",".join(
                r[1]
                for r in db.execute(f"PRAGMA table_info({table})")
                if r[1] not in {"id", "user_id"}
            )

            query = f"SELECT {cols} FROM {table} WHERE user_id=? ORDER BY id"
            assert (
                db.execute(query, (1,)).fetchall() == db.execute(query, (2,)).fetchall()
            )


def test_final_backup_restores_all_financial_rows(tmp_path: Path) -> None:
    from finance_app.portability.backup import create_backup

    source = tmp_path / "legacy.db"
    migrated = tmp_path / "migrated.db"
    restored = tmp_path / "restored.db"
    legacy(source)
    original = source.read_bytes()
    stage(migrated, source)
    backup = create_backup(migrated)
    restore_database(backup, restored)
    assert source.read_bytes() == original
    validate_restore_source(restored)
    with closing(connect(migrated)) as before, closing(connect(restored)) as after:
        tables = before.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' "
            "AND name NOT LIKE 'auth_%' AND name NOT IN "
            "('user_invitations','password_reset_tokens') ORDER BY name"
        ).fetchall()
        for (table,) in tables:
            quoted = '"' + table.replace('"', '""') + '"'
            assert (
                before.execute(f"SELECT * FROM {quoted} ORDER BY rowid").fetchall()
                == after.execute(f"SELECT * FROM {quoted} ORDER BY rowid").fetchall()
            ), table
        assert totals(before) == totals(after)
        assert after.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert after.execute("PRAGMA foreign_key_check").fetchall() == []
