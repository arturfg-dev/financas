from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from finance_app.ownership import Base, Owned, owned_reference, owner_key


class Card(Owned, Base):
    __tablename__ = "credit_cards"
    __table_args__ = (
        CheckConstraint("closing_day BETWEEN 1 AND 31 AND due_day BETWEEN 1 AND 31"),
        CheckConstraint("limit_minor > 0"),
        owner_key(),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    closing_day: Mapped[int]
    due_day: Mapped[int]
    limit_minor: Mapped[int | None] = mapped_column(BigInteger)
    is_archived: Mapped[bool]


class Invoice(Owned, Base):
    __tablename__ = "credit_card_invoices"
    __table_args__ = (
        UniqueConstraint("card_id", "cycle"),
        CheckConstraint("due_date > closing_date"),
        owner_key(),
        UniqueConstraint("user_id", "card_id", "id"),
        owned_reference("card_id", "credit_cards"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column()
    cycle: Mapped[date]
    closing_date: Mapped[date]
    due_date: Mapped[date] = mapped_column(index=True)


class Plan(Owned, Base):
    __tablename__ = "installment_plans"
    __table_args__ = (
        CheckConstraint("amount_minor > 0 AND installment_count BETWEEN 1 AND 120"),
        owner_key(),
        UniqueConstraint("user_id", "card_id", "id"),
        owned_reference("card_id", "credit_cards"),
        owned_reference("category_id", "categories"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(index=True)
    description: Mapped[str] = mapped_column(String(200))
    purchase_date: Mapped[date] = mapped_column(index=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    category_id: Mapped[int | None] = mapped_column(index=True)
    installment_count: Mapped[int]


class Installment(Owned, Base):
    __tablename__ = "card_installments"
    __table_args__ = (
        UniqueConstraint("plan_id", "number"),
        CheckConstraint("amount_minor > 0 AND number > 0"),
        owner_key(),
        UniqueConstraint("user_id", "invoice_id", "id"),
        owned_reference("plan_id", "installment_plans", "card_id"),
        owned_reference("invoice_id", "credit_card_invoices", "card_id"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column()
    invoice_id: Mapped[int] = mapped_column(index=True)
    number: Mapped[int]
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    cancelled: Mapped[bool]
    card_id: Mapped[int]


class Payment(Owned, Base):
    __tablename__ = "credit_card_invoice_payments"
    __table_args__ = (
        CheckConstraint("amount_minor > 0"),
        owner_key(),
        UniqueConstraint("user_id", "invoice_id", "id"),
        owned_reference("invoice_id", "credit_card_invoices"),
        owned_reference("account_id", "accounts"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(index=True)
    account_id: Mapped[int] = mapped_column(index=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    paid_date: Mapped[date] = mapped_column(index=True)


class Allocation(Owned, Base):
    __tablename__ = "invoice_payment_allocations"
    __table_args__ = (
        CheckConstraint("amount_minor > 0"),
        owned_reference("payment_id", "credit_card_invoice_payments", "invoice_id"),
        owned_reference("installment_id", "card_installments", "invoice_id"),
    )
    payment_id: Mapped[int] = mapped_column(primary_key=True)
    installment_id: Mapped[int] = mapped_column(primary_key=True, index=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    invoice_id: Mapped[int]
