"""Reserve identifiers for transactions and scenarios without rewriting financial rows."""

import json
from pathlib import Path

import sqlalchemy as sa

from alembic import op
from finance_app.portability.backup import create_backup, validate_restore_source

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Finish earlier revisions before taking a restorable snapshot of the 0005 schema.
    with op.get_context().autocommit_block():
        pass
    connection = op.get_bind()
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    database = connection.engine.url.database
    if op.get_context().config.attributes.get("existing_database", True):
        if not database or database == ":memory:":
            raise RuntimeError("A migração exige um banco em arquivo para o backup.")
        backup = create_backup(Path(database))
        validate_restore_source(backup)

    last_transaction = connection.exec_driver_sql(
        "SELECT COALESCE(MAX(id), 0) FROM transactions"
    ).scalar_one()
    for (receipt,) in connection.exec_driver_sql(
        "SELECT converted_transaction_ids FROM planning_scenarios WHERE converted_date IS NOT NULL"
    ):
        ids = json.loads(receipt)
        if not isinstance(ids, list) or any(
            type(item) is not int or item <= 0 for item in ids
        ):
            raise RuntimeError(
                "Recibo de conversão inválido. Verifique o backup antes de prosseguir."
            )
        if ids:
            last_transaction = max(last_transaction, max(ids))
    last_scenario = connection.exec_driver_sql(
        "SELECT COALESCE(MAX(id), 0) FROM planning_scenarios"
    ).scalar_one()
    counters = op.create_table(
        "financial_id_counters",
        sa.Column("entity", sa.String(30), primary_key=True),
        sa.Column("last_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("last_id BETWEEN 0 AND 9007199254740991"),
    )
    op.bulk_insert(
        counters,
        [
            {"entity": "transactions", "last_id": last_transaction},
            {"entity": "planning_scenarios", "last_id": last_scenario},
        ],
    )


def downgrade() -> None:
    raise RuntimeError("Migração destrutiva não suportada. Restaure o backup anterior.")
