"""Accounts and essential transactions."""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("opening_balance_minor", sa.BigInteger, nullable=True),
        sa.Column("opening_balance_date", sa.Date, nullable=False),
        sa.Column("is_archived", sa.Boolean, nullable=False),
        sa.CheckConstraint("kind IN ('checking','savings','cash','wallet','other')"),
    )
    op.create_table(
        "transactions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("description", sa.String(200), nullable=False),
        sa.Column("amount_minor", sa.BigInteger, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column(
            "account_id", sa.Integer, sa.ForeignKey("accounts.id"), nullable=False
        ),
        sa.Column("destination_account_id", sa.Integer, sa.ForeignKey("accounts.id")),
        sa.Column("category_id", sa.Integer, sa.ForeignKey("categories.id")),
        sa.Column("payment_method", sa.String(20), nullable=False),
        sa.Column("transaction_date", sa.Date, nullable=False),
        sa.Column("due_date", sa.Date),
        sa.Column("settlement_date", sa.Date),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("notes", sa.String(1000)),
        sa.CheckConstraint("amount_minor > 0"),
        sa.CheckConstraint("currency = 'BRL'"),
        sa.CheckConstraint(
            "kind IN ('income','expense','investment_contribution','investment_withdrawal','transfer')"
        ),
        sa.CheckConstraint("status IN ('planned','pending','settled','cancelled')"),
        sa.CheckConstraint("(status = 'settled') = (settlement_date IS NOT NULL)"),
        sa.CheckConstraint(
            "(kind = 'transfer' AND destination_account_id IS NOT NULL AND destination_account_id != account_id AND category_id IS NULL) OR (kind != 'transfer' AND destination_account_id IS NULL)"
        ),
        sa.CheckConstraint(
            "kind NOT IN ('investment_contribution','investment_withdrawal') OR category_id IS NULL"
        ),
        sa.CheckConstraint(
            "payment_method IN ('pix','debit','cash','boleto','bank_transfer','other')"
        ),
    )
    for column in (
        "transaction_date",
        "due_date",
        "status",
        "category_id",
        "account_id",
        "destination_account_id",
        "settlement_date",
    ):
        op.create_index(f"ix_transactions_{column}", "transactions", [column])


def downgrade() -> None:
    raise RuntimeError("Migração destrutiva não suportada; restaure um backup.")
