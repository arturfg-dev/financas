"""Credit cards, invoices, and recurring rules."""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column(
            "is_restricted", sa.Boolean(), nullable=False, server_default=sa.text("0")
        ),
    )
    op.create_table(
        "credit_cards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("closing_day", sa.Integer(), nullable=False),
        sa.Column("due_day", sa.Integer(), nullable=False),
        sa.Column("limit_minor", sa.BigInteger(), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False),
        sa.CheckConstraint("closing_day BETWEEN 1 AND 31 AND due_day BETWEEN 1 AND 31"),
        sa.CheckConstraint("limit_minor > 0"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "credit_card_invoices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("cycle", sa.Date(), nullable=False),
        sa.Column("closing_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.CheckConstraint("due_date > closing_date"),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["credit_cards.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("card_id", "cycle"),
    )
    op.create_index(
        op.f("ix_credit_card_invoices_due_date"),
        "credit_card_invoices",
        ["due_date"],
        unique=False,
    )
    op.create_table(
        "installment_plans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("installment_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("amount_minor > 0 AND installment_count BETWEEN 1 AND 120"),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["credit_cards.id"],
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_installment_plans_card_id"),
        "installment_plans",
        ["card_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_installment_plans_category_id"),
        "installment_plans",
        ["category_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_installment_plans_purchase_date"),
        "installment_plans",
        ["purchase_date"],
        unique=False,
    )
    op.create_table(
        "recurring_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=True),
        sa.Column("account_id", sa.Integer(), nullable=True),
        sa.Column("card_id", sa.Integer(), nullable=True),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("payment_method", sa.String(length=20), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("frequency", sa.String(length=15), nullable=False),
        sa.Column("interval_days", sa.Integer(), nullable=True),
        sa.Column("monthly_day", sa.Integer(), nullable=True),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("variable", sa.Boolean(), nullable=False),
        sa.Column("subscription", sa.Boolean(), nullable=False),
        sa.Column("main_income", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "(payment_method = 'credit' AND card_id IS NOT NULL AND account_id IS NULL AND kind = 'expense') OR (payment_method != 'credit' AND account_id IS NOT NULL AND card_id IS NULL)"
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["credit_cards.id"],
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_recurring_rules_account_id"),
        "recurring_rules",
        ["account_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_recurring_rules_card_id"), "recurring_rules", ["card_id"], unique=False
    )
    op.create_index(
        op.f("ix_recurring_rules_category_id"),
        "recurring_rules",
        ["category_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_recurring_rules_state"), "recurring_rules", ["state"], unique=False
    )
    op.create_table(
        "card_installments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("cancelled", sa.Boolean(), nullable=False),
        sa.CheckConstraint("amount_minor > 0 AND number > 0"),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["credit_card_invoices.id"],
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["installment_plans.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_id", "number"),
    )
    op.create_index(
        op.f("ix_card_installments_invoice_id"),
        "card_installments",
        ["invoice_id"],
        unique=False,
    )
    op.create_table(
        "credit_card_invoice_payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("paid_date", sa.Date(), nullable=False),
        sa.CheckConstraint("amount_minor > 0"),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["credit_card_invoices.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_credit_card_invoice_payments_account_id"),
        "credit_card_invoice_payments",
        ["account_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_credit_card_invoice_payments_invoice_id"),
        "credit_card_invoice_payments",
        ["invoice_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_credit_card_invoice_payments_paid_date"),
        "credit_card_invoice_payments",
        ["paid_date"],
        unique=False,
    )
    op.create_table(
        "recurring_occurrences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("rule_id", sa.Integer(), nullable=False),
        sa.Column("scheduled_date", sa.Date(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("plan_id", sa.Integer(), nullable=True),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.CheckConstraint("transaction_id IS NULL OR plan_id IS NULL"),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["installment_plans.id"],
        ),
        sa.ForeignKeyConstraint(
            ["rule_id"],
            ["recurring_rules.id"],
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id"], ["transactions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_id"),
        sa.UniqueConstraint("rule_id", "scheduled_date"),
        sa.UniqueConstraint("transaction_id"),
    )
    op.create_index(
        op.f("ix_recurring_occurrences_scheduled_date"),
        "recurring_occurrences",
        ["scheduled_date"],
        unique=False,
    )
    op.create_table(
        "invoice_payment_allocations",
        sa.Column("payment_id", sa.Integer(), nullable=False),
        sa.Column("installment_id", sa.Integer(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount_minor > 0"),
        sa.ForeignKeyConstraint(
            ["installment_id"],
            ["card_installments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["credit_card_invoice_payments.id"],
        ),
        sa.PrimaryKeyConstraint("payment_id", "installment_id"),
    )
    op.create_index(
        op.f("ix_invoice_payment_allocations_installment_id"),
        "invoice_payment_allocations",
        ["installment_id"],
        unique=False,
    )


def downgrade() -> None:
    raise RuntimeError("Migração destrutiva não suportada; restaure um backup.")
