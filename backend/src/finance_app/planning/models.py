from datetime import date

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from finance_app.identifiers import financial_id
from finance_app.ownership import Base, Owned, owned_reference, owner_key


class Scenario(Owned, Base):
    __tablename__ = "planning_scenarios"
    __table_args__ = (
        CheckConstraint("horizon_months IN (3, 6, 12)"),
        CheckConstraint(
            "amount_minor > 0 AND down_payment_minor >= 0 AND down_payment_minor < amount_minor"
        ),
        CheckConstraint("installment_count BETWEEN 1 AND 120"),
        CheckConstraint("alert_threshold_minor >= 0"),
        owner_key(),
        owned_reference("account_id", "accounts"),
        owned_reference("card_id", "credit_cards"),
        owned_reference("converted_plan_id", "installment_plans", "card_id"),
        CheckConstraint("converted_plan_id IS NULL OR card_id IS NOT NULL"),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True, default=financial_id("planning_scenarios")
    )
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(180))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    purchase_date: Mapped[date]
    horizon_months: Mapped[int]
    installment_count: Mapped[int]
    first_due_date: Mapped[date | None]
    down_payment_minor: Mapped[int] = mapped_column(BigInteger)
    account_id: Mapped[int | None] = mapped_column()
    card_id: Mapped[int | None] = mapped_column()
    payment_method: Mapped[str] = mapped_column(String(20))
    alert_threshold_minor: Mapped[int] = mapped_column(BigInteger)
    converted_date: Mapped[date | None]
    converted_plan_id: Mapped[int | None] = mapped_column()
    legacy_transaction_ids: Mapped[str | None] = mapped_column(String)
    receipts: Mapped[list["ConversionItem"]] = relationship(
        order_by="ConversionItem.position", viewonly=True
    )

    @property
    def converted_transaction_ids(self) -> list[int]:
        return [row.historical_transaction_id for row in self.receipts]


class ConversionItem(Owned, Base):
    __tablename__ = "planning_conversion_transactions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "scenario_id"],
            ["planning_scenarios.user_id", "planning_scenarios.id"],
            ondelete="CASCADE",
        ),
        owned_reference("transaction_id", "transactions"),
        CheckConstraint("position >= 0"),
        CheckConstraint("historical_transaction_id BETWEEN 1 AND 9007199254740991"),
        CheckConstraint(
            "transaction_id IS NULL OR transaction_id = historical_transaction_id"
        ),
        UniqueConstraint("historical_transaction_id"),
    )
    scenario_id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    historical_transaction_id: Mapped[int]
    transaction_id: Mapped[int | None]
