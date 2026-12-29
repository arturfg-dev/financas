import csv
import io
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from owner_fixture import prepare_owner

from finance_app.database import engine_for
from finance_app.portability.backup import create_backup


@pytest.fixture
def data_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, Path]:
    database = tmp_path / "finance.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(database))
    return prepare_owner(), database


def post(client: TestClient, path: str, payload: dict) -> dict:
    response = client.post(f"/api/v1/{path}", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def seed_account(client: TestClient) -> int:
    return post(
        client,
        "accounts",
        {
            "name": "Caixa sintético",
            "kind": "cash",
            "opening_balance_minor": 100_000,
            "opening_balance_date": "2024-01-01",
        },
    )["id"]


def test_csv_preserves_money_dates_and_portuguese_text_without_spreadsheet_formulas(
    data_client: tuple[TestClient, Path],
) -> None:
    client, _database = data_client
    account = seed_account(client)
    transaction = post(
        client,
        "transactions",
        {
            "kind": "expense",
            "description": 'Café; "almoço"',
            "amount_minor": 9_007_199_254_740_991,
            "account_id": account,
            "payment_method": "pix",
            "status": "settled",
            "transaction_date": "2025-01-20",
            "settlement_date": "2025-02-01",
            "notes": "  =2+2\r\nNota sintética",
        },
    )
    card = post(
        client,
        "credit/cards",
        {
            "name": "Cartão sintético",
            "closing_day": 20,
            "due_day": 5,
        },
    )
    post(
        client,
        "credit/purchases",
        {
            "card_id": card["id"],
            "description": "Compra sintética",
            "amount_minor": 1234,
            "purchase_date": "2025-01-21",
        },
    )
    invoice_id = client.get("/api/v1/credit/invoices").json()[0]["id"]
    post(
        client,
        f"credit/invoices/{invoice_id}/payments",
        {
            "account_id": account,
            "amount_minor": 123,
            "paid_date": "2025-02-01",
        },
    )
    response = client.get("/api/v1/exports/transactions")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="financas-transacoes-'
    )
    assert response.headers["cache-control"] == "no-store"
    assert response.content.startswith(b"\xef\xbb\xbf")
    records = list(
        csv.DictReader(
            io.StringIO(response.content.decode("utf-8-sig"), newline=""), delimiter=";"
        )
    )
    assert [row["origem"] for row in records] == [
        "lancamento",
        "parcela_cartao",
        "pagamento_fatura",
    ]
    common, installment, payment = records
    assert common["descricao"] == 'Café; "almoço"'
    assert common["valor_centavos"] == "9007199254740991"
    assert common["moeda"] == "BRL"
    assert common["competencia"] == "2025-01"
    assert common["liquidacao"] == "2025-02-01"
    assert common["observacoes"] == "'=2+2\r\nNota sintética"
    assert installment["competencia"] == "2025-03"
    assert installment["liquidacao"] == ""
    assert installment["tipo"] == "expense"
    assert installment["fatura_id"] == payment["fatura_id"] == str(invoice_id)
    assert payment["tipo"] == "invoice_payment"
    assert payment["valor_centavos"] == "123"
    assert client.get("/api/v1/transactions").json()["items"] == [transaction]


def test_backup_download_and_restore_into_clean_installation(
    data_client: tuple[TestClient, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, database = data_client
    # Keep the WAL writer connected while the operator backup runs.
    with closing(sqlite3.connect(database)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        account = seed_account(client)
        writer.execute(
            "UPDATE accounts SET opening_balance_minor=123456 WHERE id=?", (account,)
        )
        writer.commit()
        assert database.with_name("finance.db-wal").stat().st_size > 0
        assert client.post("/api/v1/backups").status_code in (404, 405)
        result = subprocess.run(
            [sys.executable, "-m", "finance_app.portability", "backup"],
            capture_output=True,
            check=True,
            text=True,
        )
        stored = Path(result.stdout.strip())
        assert stored.parent == database.parent / "backups"
        assert stored.stat().st_mode & 0o777 == 0o600
        assert client.get(f"/api/v1/backups/{stored.name}").status_code == 404
    assert not list(stored.parent.glob(".backup-*"))
    disguised = stored.with_name("financas-20000101T000000Z-0123456789ab.sqlite3")
    disguised.symlink_to(stored)
    assert client.get(f"/api/v1/backups/{disguised.name}").status_code == 404
    assert client.get("/api/v1/backups/arbitrario.sqlite3").status_code == 404

    target = tmp_path / "clean" / "finance.db"
    monkeypatch.setenv("FINANCE_DB_PATH", str(target))
    assert client.get("/api/v1/ready").status_code == 503
    assert not target.exists()
    subprocess.run(
        [sys.executable, "-m", "finance_app.portability", "restore", "--offline", "-"],
        input=stored.read_bytes(),
        capture_output=True,
        check=True,
    )
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    assert client.get("/api/v1/ready").json() == {"status": "ok"}
    assert client.get("/api/v1/accounts").status_code == 401
    with closing(sqlite3.connect(target)) as restored:
        assert restored.execute(
            "SELECT opening_balance_minor FROM accounts"
        ).fetchone() == (123456,)


def test_restore_rejects_wrong_file_and_newer_revision_and_preserves_previous_database(
    data_client: tuple[TestClient, Path],
    tmp_path: Path,
) -> None:
    client, database = data_client
    seed_account(client)
    original = database.read_bytes()
    wrong_file = tmp_path / "wrong.sqlite3"
    wrong_file.write_text("arquivo inválido", encoding="utf-8")
    command = [sys.executable, "-m", "finance_app.portability", "restore"]
    assert (
        subprocess.run(
            [*command, str(database)], capture_output=True, check=False
        ).returncode
        != 0
    )
    rejected = subprocess.run(
        [*command, "--offline", str(wrong_file)], capture_output=True, check=False
    )
    assert rejected.returncode != 0
    assert database.read_bytes() == original

    valid_backup = create_backup(database)
    advanced = tmp_path / "newer.sqlite3"
    advanced.write_bytes(valid_backup.read_bytes())
    with closing(sqlite3.connect(advanced)) as connection:
        connection.execute("UPDATE alembic_version SET version_num = 'future_revision'")
        connection.commit()
    rejected = subprocess.run(
        [*command, "--offline", str(advanced)], capture_output=True, check=False
    )
    assert rejected.returncode != 0
    assert database.read_bytes() == original

    # Simulate a full stop before replacing the database inode.
    engine_for(database).dispose()
    env = dict(os.environ, FINANCE_DB_PATH=str(database))
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("UPDATE accounts SET opening_balance_minor = 42")
        connection.commit()
    subprocess.run(
        [*command, "--offline", str(valid_backup)],
        env=env,
        capture_output=True,
        check=True,
    )
    assert client.get("/api/v1/accounts").status_code == 401
    with closing(sqlite3.connect(database)) as restored:
        assert restored.execute(
            "SELECT opening_balance_minor FROM accounts"
        ).fetchone() == (100000,)
    preserved = next(
        item
        for item in valid_backup.parent.glob("financas-*.sqlite3")
        if item != valid_backup
    )
    with closing(sqlite3.connect(preserved)) as connection:
        assert connection.execute(
            "SELECT opening_balance_minor FROM accounts"
        ).fetchone() == (42,)
