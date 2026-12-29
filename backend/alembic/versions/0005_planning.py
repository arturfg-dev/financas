"""Saved purchase hypotheses and conversion receipts."""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "planning_scenarios",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(180), nullable=False),
        sa.Column("amount_minor", sa.BigInteger, nullable=False),
        sa.Column("purchase_date", sa.Date, nullable=False),
        sa.Column("horizon_months", sa.Integer, nullable=False),
        sa.Column("installment_count", sa.Integer, nullable=False),
        sa.Column("first_due_date", sa.Date),
        sa.Column("down_payment_minor", sa.BigInteger, nullable=False),
        sa.Column("account_id", sa.Integer, sa.ForeignKey("accounts.id")),
        sa.Column("card_id", sa.Integer, sa.ForeignKey("credit_cards.id")),
        sa.Column("payment_method", sa.String(20), nullable=False),
        sa.Column("alert_threshold_minor", sa.BigInteger, nullable=False),
        sa.Column("converted_date", sa.Date),
        sa.Column(
            "converted_plan_id", sa.Integer, sa.ForeignKey("installment_plans.id")
        ),
        sa.Column("converted_transaction_ids", sa.JSON, nullable=False),
        sa.CheckConstraint("horizon_months IN (3, 6, 12)"),
        sa.CheckConstraint(
            "amount_minor > 0 AND down_payment_minor >= 0 AND down_payment_minor < amount_minor"
        ),
        sa.CheckConstraint("installment_count BETWEEN 1 AND 120"),
        sa.CheckConstraint("alert_threshold_minor >= 0"),
    )


def downgrade() -> None:
    raise RuntimeError("Migração destrutiva não suportada; restaure um backup.")
