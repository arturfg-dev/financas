from typing import Literal

from sqlalchemy import CheckConstraint, Column, Integer, String, Table, select
from sqlalchemy.sql.selectable import ScalarSelect

from finance_app.ownership import Base

counters = Table(
    "financial_id_counters",
    Base.metadata,
    Column("entity", String(30), primary_key=True),
    Column("last_id", Integer, nullable=False),
    CheckConstraint("last_id BETWEEN 0 AND 9007199254740991"),
)


def financial_id(
    entity: Literal["transactions", "planning_scenarios"],
) -> ScalarSelect[int]:
    """Compute the ID within INSERT. The 0007 trigger advances the counter atomically."""
    return (
        select(counters.c.last_id + 1)
        .where(counters.c.entity == entity)
        .scalar_subquery()
    )
