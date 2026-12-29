from datetime import date
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import select
from sqlalchemy.orm import Session

from finance_app.calendar_rules import anchored_day, month_start
from finance_app.categories import Category
from finance_app.credit.models import Allocation, Card, Installment, Invoice, Plan
from finance_app.ownership import check_owner, find_owned, owner_id, require_owned

Amount = Annotated[StrictInt, Field(gt=0, le=9_007_199_254_740_991)]


class PurchaseInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    card_id: StrictInt
    description: str = Field(min_length=1, max_length=200)
    purchase_date: Annotated[date, Field(ge=date(1900, 1, 1))]
    amount_minor: Amount
    category_id: StrictInt | None = None
    installment_count: StrictInt = Field(default=1, ge=1, le=120)


def cycle_dates(cycle: date, closing_day: int, due_day: int) -> tuple[date, date]:
    closing = anchored_day(cycle, closing_day)
    due = anchored_day(cycle, due_day)
    if due_day <= closing_day or due <= closing:
        due = anchored_day(month_start(cycle, 1), due_day)
    return closing, due


def invoice_for_cycle(session: Session, card: Card, cycle: date) -> Invoice:
    check_owner(session, card)
    existing = session.scalar(
        select(Invoice)
        .where(Invoice.user_id == owner_id(session))
        .where(Invoice.card_id == card.id, Invoice.cycle == cycle)
    )
    if existing is not None:
        return existing
    closing, due = cycle_dates(cycle, card.closing_day, card.due_day)
    return Invoice(
        user_id=owner_id(session),
        card_id=card.id,
        cycle=cycle,
        closing_date=closing,
        due_date=due,
    )


def first_cycle(session: Session, card: Card, purchase: date) -> date:
    cycle = month_start(purchase)
    invoice = invoice_for_cycle(session, card, cycle)
    return cycle if purchase < invoice.closing_date else month_start(cycle, 1)


def split_amount(amount: int, count: int) -> list[int]:
    if count > amount:
        raise HTTPException(422, "Cada parcela deve ter pelo menos um centavo.")
    base, remainder = divmod(amount, count)
    return [base + (index < remainder) for index in range(count)]


def invoice_items(session: Session, invoice: Invoice) -> list[Installment]:
    check_owner(session, invoice)
    return list(
        session.scalars(
            select(Installment)
            .where(Installment.user_id == owner_id(session))
            .where(Installment.invoice_id == invoice.id)
            .order_by(Installment.id)
        )
    )


def allocations(session: Session, items: list[Installment]) -> dict[int, int]:
    for item in items:
        check_owner(session, item)
    result = dict.fromkeys((item.id for item in items), 0)
    for allocation in session.scalars(
        select(Allocation)
        .where(Allocation.user_id == owner_id(session))
        .where(Allocation.installment_id.in_(result))
    ):
        result[allocation.installment_id] += allocation.amount_minor
    return result


def planned_installments(
    session: Session, card: Card, purchase_date: date, amount: int, count: int
) -> list[tuple[Invoice, int]]:
    cycle = first_cycle(session, card, purchase_date)
    return [
        (invoice_for_cycle(session, card, month_start(cycle, index)), part)
        for index, part in enumerate(split_amount(amount, count))
    ]


def register_purchase(
    session: Session, payload: PurchaseInput, reference_date: date
) -> Plan:
    card = find_owned(session, Card, payload.card_id)
    if card is None or card.is_archived:
        raise HTTPException(422, "Selecione um cartão ativo.")
    if payload.purchase_date > reference_date:
        raise HTTPException(422, "A data da compra não pode estar no futuro.")
    if payload.category_id is not None:
        category = find_owned(session, Category, payload.category_id)
        if category is None or category.kind != "expense" or category.is_archived:
            raise HTTPException(422, "Selecione uma categoria ativa de despesa.")

    parts = planned_installments(
        session,
        card,
        payload.purchase_date,
        payload.amount_minor,
        payload.installment_count,
    )
    plan = Plan(**payload.model_dump())
    session.add(plan)
    session.flush()
    for index, (invoice, amount) in enumerate(parts):
        session.add(invoice)
        session.flush()
        session.add(
            Installment(
                card_id=plan.card_id,
                plan_id=plan.id,
                invoice_id=invoice.id,
                number=index + 1,
                amount_minor=amount,
                cancelled=False,
            )
        )
    return plan


class PurchaseEdit(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    description: str = Field(min_length=1, max_length=200)
    amount_minor: Amount
    category_id: StrictInt | None = None


class PurchaseView(PurchaseEdit):
    id: int
    card_id: int
    purchase_date: date
    installment_count: int


class PurchasePartImpact(BaseModel):
    id: int
    number: int
    invoice_id: int
    due_date: date
    old_amount_minor: int
    new_amount_minor: int


class PurchaseImpact(BaseModel):
    before: PurchaseView
    after: PurchaseEdit
    installments: list[PurchasePartImpact]


def purchase_view(plan: Plan) -> PurchaseView:
    return PurchaseView.model_validate(plan, from_attributes=True)


def purchase_edit_impact(
    session: Session, plan: Plan, payload: PurchaseEdit
) -> tuple[PurchaseImpact, list[Installment]]:
    check_owner(session, plan)
    parts = list(
        session.scalars(
            select(Installment)
            .where(
                Installment.user_id == owner_id(session),
                Installment.plan_id == plan.id,
            )
            .order_by(Installment.number)
        )
    )
    paid = allocations(session, parts)
    if any(part.cancelled or paid[part.id] for part in parts):
        raise HTTPException(
            409, "Compras com parcelas pagas ou canceladas não podem ser editadas."
        )
    if len(parts) != plan.installment_count:
        raise HTTPException(
            409, "Parcelamento inconsistente. A compra não foi alterada."
        )
    if payload.category_id is not None and payload.category_id != plan.category_id:
        category = find_owned(session, Category, payload.category_id)
        if category is None or category.kind != "expense" or category.is_archived:
            raise HTTPException(422, "Selecione uma categoria ativa de despesa.")
    amounts = split_amount(payload.amount_minor, plan.installment_count)
    return PurchaseImpact(
        before=purchase_view(plan),
        after=payload,
        installments=[
            PurchasePartImpact(
                id=part.id,
                number=part.number,
                invoice_id=part.invoice_id,
                due_date=require_owned(session, Invoice, part.invoice_id).due_date,
                old_amount_minor=part.amount_minor,
                new_amount_minor=amount,
            )
            for part, amount in zip(parts, amounts, strict=True)
        ],
    ), parts


def edit_purchase(
    session: Session, plan: Plan, payload: PurchaseEdit, confirmed: PurchaseImpact
) -> PurchaseView:
    impact, parts = purchase_edit_impact(session, plan, payload)
    if confirmed != impact:
        raise HTTPException(409, "A compra mudou. Revise o impacto antes de confirmar.")
    for key, value in payload.model_dump().items():
        setattr(plan, key, value)
    for part, change in zip(parts, impact.installments, strict=True):
        part.amount_minor = change.new_amount_minor
    return purchase_view(plan)
