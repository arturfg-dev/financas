"""Convert the offline single-owner snapshot into an explicitly owned ledger."""

import json
import sqlite3
from pathlib import Path

from sqlalchemy.engine import Connection

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

# Parents first. Reverse this order when dropping the old graph.
TABLES = (
    "user_settings",
    "categories",
    "accounts",
    "credit_cards",
    "transactions",
    "credit_card_invoices",
    "installment_plans",
    "recurring_rules",
    "card_installments",
    "credit_card_invoice_payments",
    "recurring_occurrences",
    "invoice_payment_allocations",
    "planning_scenarios",
)
DERIVED = {
    "card_installments": (
        "card_id",
        "(SELECT card_id FROM installment_plans WHERE id=old.plan_id)",
    ),
    "invoice_payment_allocations": (
        "invoice_id",
        "(SELECT invoice_id FROM credit_card_invoice_payments WHERE id=old.payment_id)",
    ),
}


def rebuild(db: Connection, table: str, owner: int) -> None:
    # Insert using SQLite directly, avoiding any date, JSON or monetary re-encoding.
    columns = [
        row[1] for row in db.exec_driver_sql(f"PRAGMA table_info(legacy_{table})")
    ]
    target = [
        "legacy_transaction_ids" if col == "converted_transaction_ids" else col
        for col in columns
    ]
    if not all(column.isidentifier() and column.isascii() for column in columns):
        raise RuntimeError("Colunas inesperadas na revisão de origem.")
    before = ", ".join(columns)
    after = ", ".join(target)
    expressions = [f"old.{column}" for column in columns]
    if table in DERIVED:
        column, expression = DERIVED[table]
        target.append(column)
        expressions.append(expression)
    db.exec_driver_sql(
        f"INSERT INTO {table} ({', '.join(target)}, user_id) "
        f"SELECT {', '.join(expressions)}, ? FROM legacy_{table} AS old",
        (owner,),
    )
    # Check both directions, including deleted-ID receipts, NULLs, dates and every cent.
    old = f"SELECT {before} FROM legacy_{table}"
    new = f"SELECT {after} FROM {table} WHERE user_id = ?"
    for query in (f"{old} EXCEPT {new}", f"{new} EXCEPT {old}"):
        if db.exec_driver_sql(query + " LIMIT 1", (owner,)).first():
            raise RuntimeError(f"Divergência ao conferir {table}.")


def migrate_receipts(db: Connection) -> None:
    limits = dict(
        db.exec_driver_sql("SELECT entity,last_id FROM financial_id_counters").all()
    )
    for entity in ("transactions", "planning_scenarios"):
        if (
            db.exec_driver_sql(f"SELECT COALESCE(MAX(id),0) FROM {entity}").scalar_one()
            > limits[entity]
        ):
            raise RuntimeError("Contador financeiro inconsistente.")
    if db.exec_driver_sql("""
        SELECT 1 FROM planning_scenarios s JOIN installment_plans p
          ON p.id=s.converted_plan_id
        WHERE p.purchase_date != s.purchase_date
           OR p.amount_minor != s.amount_minor - s.down_payment_minor
           OR p.installment_count != s.installment_count
        LIMIT 1
    """).first():
        raise RuntimeError("Plano convertido incompatível com o cenário original.")
    rows = db.exec_driver_sql(
        """SELECT id, user_id, converted_date, legacy_transaction_ids, card_id,
                  converted_plan_id, installment_count, down_payment_minor,
                  account_id, purchase_date, description, amount_minor
             FROM planning_scenarios"""
    )
    for row in rows.mappings():
        ids = json.loads(row["legacy_transaction_ids"])
        converted = row["converted_date"] is not None
        credit = row["card_id"] is not None
        expected = int(row["down_payment_minor"] > 0) + (
            0 if credit else row["installment_count"]
        )
        if (
            not isinstance(ids, list)
            or any(
                type(item) is not int or not 0 < item <= limits["transactions"]
                for item in ids
            )
            or len(set(ids)) != len(ids)
            or len(ids) != (expected if converted else 0)
            or (row["converted_plan_id"] is not None) != (converted and credit)
        ):
            raise RuntimeError("Recibo de conversão inconsistente. Revise a origem.")
        for position, historical_id in enumerate(ids):
            live = db.exec_driver_sql(
                "SELECT kind,account_id,description,amount_minor FROM transactions WHERE id=?",
                (historical_id,),
            ).first()
            # A pre-0006 ID may have been recycled. Do not link a conflicting row.
            entry = position == 0 and row["down_payment_minor"] > 0
            number = position + 1 - int(row["down_payment_minor"] > 0)
            part, remainder = divmod(
                row["amount_minor"] - row["down_payment_minor"],
                row["installment_count"],
            )
            expected_amount = (
                row["down_payment_minor"] if entry else part + int(number <= remainder)
            )
            suffix = (
                " · Entrada"
                if entry
                else (
                    f" · {number}/{row['installment_count']}"
                    if row["installment_count"] > 1
                    else ""
                )
            )
            if live and tuple(live) != (
                "expense",
                row["account_id"],
                row["description"] + suffix,
                expected_amount,
            ):
                raise RuntimeError(
                    "Vínculo histórico ambíguo. Confira a cópia anterior à 0006."
                )
            db.exec_driver_sql(
                """INSERT INTO planning_conversion_transactions
                   (scenario_id, position, historical_transaction_id, transaction_id, user_id)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    row["id"],
                    position,
                    historical_id,
                    historical_id if live else None,
                    row["user_id"],
                ),
            )
        migrated = (
            db.exec_driver_sql(
                "SELECT historical_transaction_id FROM planning_conversion_transactions WHERE scenario_id=? ORDER BY position",
                (row["id"],),
            )
            .scalars()
            .all()
        )
        if migrated != ids:
            raise RuntimeError("Recibo incompleto.")


def upgrade() -> None:
    owner = op.get_context().config.attributes.get("initial_owner")
    if not owner:
        raise RuntimeError("Use o comando offline bootstrap-owner.")
    db = op.get_bind()
    db.exec_driver_sql("BEGIN IMMEDIATE")
    if db.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 1:
        raise RuntimeError("Ative a integridade referencial.")
    if set(
        db.exec_driver_sql("SELECT entity FROM financial_id_counters").scalars()
    ) != {"transactions", "planning_scenarios"}:
        raise RuntimeError("Contadores financeiros ausentes ou incompatíveis.")
    if db.exec_driver_sql("SELECT count(*) FROM user_settings").scalar_one() != 1:
        raise RuntimeError("Configurações legadas inconsistentes.")
    if db.exec_driver_sql(
        "SELECT 1 FROM sqlite_schema WHERE type='trigger' LIMIT 1"
    ).first():
        raise RuntimeError("Gatilhos não previstos na origem. Revise a cópia.")
    for table in reversed(TABLES):
        for (index,) in db.exec_driver_sql(
            "SELECT name FROM sqlite_schema WHERE type='index' AND tbl_name=? AND sql IS NOT NULL",
            (table,),
        ).all():
            db.exec_driver_sql('DROP INDEX "' + index.replace('"', '""') + '"')
        db.exec_driver_sql(f"ALTER TABLE {table} RENAME TO legacy_{table}")

    # sqlite3.executescript would commit the migration prematurely.
    triggers = []
    statement = ""
    for line in (
        Path(__file__)
        .with_name("0007_schema.sql")
        .read_text(encoding="utf8")
        .splitlines(True)
    ):
        statement += line
        if sqlite3.complete_statement(statement):
            if statement.strip().startswith("CREATE TRIGGER"):
                triggers.append(statement)
            else:
                db.exec_driver_sql(statement)
            statement = ""
    if statement.strip():
        raise RuntimeError("Esquema incompleto.")
    result = db.exec_driver_sql(
        """INSERT INTO users(email, normalized_email, display_name, password_hash, role,
                   created_at, updated_at, password_changed_at)
           VALUES (:email,:normalized_email,:display_name,:password_hash,'admin',:now,:now,:now)""",
        owner,
    )
    user_id = result.lastrowid
    assert user_id is not None
    for table in TABLES:
        rebuild(db, table, user_id)
    migrate_receipts(db)
    for trigger in triggers:
        db.exec_driver_sql(trigger)
    for table in reversed(TABLES):
        db.exec_driver_sql(f"DROP TABLE legacy_{table}")
    for entity in ("transactions", "planning_scenarios"):
        # AFTER INSERT also sees the actual ID allocated by a raw SQLite insert.
        db.exec_driver_sql(f"""CREATE TRIGGER advance_{entity} AFTER INSERT ON {entity}
        BEGIN
            UPDATE financial_id_counters SET last_id=NEW.id
              WHERE entity='{entity}' AND last_id < NEW.id;
            SELECT CASE WHEN changes() != 1 THEN RAISE(ABORT,'ID financeiro já reservado') END;
        END""")
    for table in TABLES:
        if table == "invoice_payment_allocations":
            continue
        db.exec_driver_sql(f"""CREATE TRIGGER immutable_id_{table}
        BEFORE UPDATE OF id ON {table} WHEN NEW.id IS NOT OLD.id
        BEGIN SELECT RAISE(ABORT,'ID imutável'); END""")
    for table in (*TABLES, "planning_conversion_transactions"):
        db.exec_driver_sql(f"""CREATE TRIGGER immutable_owner_{table}
        BEFORE UPDATE OF user_id ON {table} WHEN NEW.user_id IS NOT OLD.user_id
        BEGIN SELECT RAISE(ABORT,'Titular imutável'); END""")
    db.exec_driver_sql(
        """INSERT INTO auth_audit_events (occurred_at,event,success,actor_id,target_id)
           VALUES (?, 'bootstrap_owner',1,?,?)""",
        (owner["now"], user_id, user_id),
    )
    if db.exec_driver_sql("PRAGMA foreign_key_check").first() or db.exec_driver_sql(
        "PRAGMA integrity_check"
    ).all() != [("ok",)]:
        raise RuntimeError("Verificação SQLite falhou.")


def downgrade() -> None:
    raise RuntimeError("Restaure o backup anterior offline.")
