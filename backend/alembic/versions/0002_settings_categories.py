"""Preferences and initial categories."""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("onboarding", sa.String, nullable=False),
        sa.Column("locale", sa.String, nullable=False),
        sa.Column("currency", sa.String, nullable=False),
        sa.Column("timezone", sa.String, nullable=False),
        sa.Column("income_day_mode", sa.String, nullable=False),
        sa.Column("main_income_day", sa.Integer),
        sa.Column("main_income_amount_minor", sa.Integer),
        sa.Column("main_income_name", sa.String(100)),
        sa.Column("main_income_variable", sa.Boolean, nullable=False),
        sa.CheckConstraint("id = 1"),
        sa.CheckConstraint(
            "main_income_day IS NULL OR main_income_day BETWEEN 1 AND 31"
        ),
        sa.CheckConstraint(
            "main_income_amount_minor IS NULL OR main_income_amount_minor >= 0"
        ),
    )
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("is_archived", sa.Boolean, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.CheckConstraint("kind IN ('income', 'expense')"),
    )
    op.execute(
        "INSERT INTO user_settings (id, onboarding, locale, currency, timezone, "
        "income_day_mode, main_income_variable) "
        "VALUES (1, 'new', 'pt-BR', 'BRL', 'America/Sao_Paulo', 'unset', 0)"
    )
    categories = sa.table(
        "categories",
        sa.column("name", sa.String),
        sa.column("kind", sa.String),
        sa.column("is_archived", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )
    names = [
        "Moradia",
        "Mercado",
        "Alimentação fora",
        "Transporte",
        "Saúde",
        "Educação",
        "Lazer",
        "Compras",
        "Contas",
        "Assinaturas",
        "Viagens",
        "Impostos",
        "Outros",
    ]
    op.bulk_insert(
        categories,
        [
            {"name": name, "kind": "expense", "is_archived": False, "sort_order": i}
            for i, name in enumerate(names)
        ]
        + [
            {
                "name": "Salário",
                "kind": "income",
                "is_archived": False,
                "sort_order": 0,
            },
            {"name": "Outros", "kind": "income", "is_archived": False, "sort_order": 1},
        ],
    )


def downgrade() -> None:
    raise RuntimeError("Migração destrutiva não suportada; restaure um backup.")
