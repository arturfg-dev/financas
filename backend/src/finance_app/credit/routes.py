from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import select
from sqlalchemy.orm import Session

from finance_app.accounts import Account, today
from finance_app.calendar_rules import month_start
from finance_app.credit.models import (
    Allocation,
    Card,
    Installment,
    Invoice,
    Payment,
    Plan,
)
from finance_app.credit.service import (
    Amount,
    PurchaseEdit,
    PurchaseImpact,
    PurchaseInput,
    PurchaseView,
    allocations,
    edit_purchase,
    invoice_for_cycle,
    invoice_items,
    purchase_edit_impact,
    purchase_view,
    register_purchase,
)
from finance_app.financial import SessionDep
from finance_app.ownership import check_owner, find_owned, owner_id, require_owned

router = APIRouter(prefix="/api/v1/credit", tags=["credit"])


class CardInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    closing_day: StrictInt = Field(ge=1, le=31)
    due_day: StrictInt = Field(ge=1, le=31)
    limit_minor: Amount | None = None
    is_archived: bool = False


class CardOutput(CardInput):
    model_config = ConfigDict(from_attributes=True)
    id: int


class PaymentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: StrictInt
    paid_date: date
    amount_minor: Amount


class PaymentOutput(PaymentInput):
    model_config = ConfigDict(from_attributes=True)
    id: int


class ItemOutput(BaseModel):
    id: int
    plan_id: int
    description: str
    number: int
    installment_count: int
    purchase_date: date
    plan_total_minor: int
    amount_minor: int
    paid_minor: str
    cancelled: bool


class InvoiceOutput(BaseModel):
    id: int
    card_id: int
    card_name: str
    cycle: date
    closing_date: date
    due_date: date
    amount_minor: str
    paid_minor: str
    outstanding_minor: str
    status: Literal["empty", "paid", "overdue", "partial", "open"]
    items: list[ItemOutput]
    payments: list[PaymentOutput]


def invoice_output(session: Session, invoice: Invoice) -> InvoiceOutput:
    check_owner(session, invoice)
    card = require_owned(session, Card, invoice.card_id)
    items = invoice_items(session, invoice)
    paid = allocations(session, items)
    payments = list(
        session.scalars(
            select(Payment)
            .where(Payment.user_id == owner_id(session))
            .where(Payment.invoice_id == invoice.id)
            .order_by(Payment.paid_date, Payment.id)
        )
    )
    amount = sum(item.amount_minor for item in items if not item.cancelled)
    paid_total = sum(payment.amount_minor for payment in payments)
    balance = amount - paid_total
    status: Literal["empty", "paid", "overdue", "partial", "open"]
    if amount == 0:
        status = "empty"
    elif balance == 0:
        status = "paid"
    elif invoice.due_date < today():
        status = "overdue"
    elif paid_total:
        status = "partial"
    else:
        status = "open"
    output_items = []
    for item in items:
        plan = require_owned(session, Plan, item.plan_id)
        output_items.append(
            ItemOutput(
                id=item.id,
                plan_id=plan.id,
                description=plan.description,
                number=item.number,
                installment_count=plan.installment_count,
                purchase_date=plan.purchase_date,
                plan_total_minor=plan.amount_minor,
                amount_minor=item.amount_minor,
                paid_minor=str(paid[item.id]),
                cancelled=item.cancelled,
            )
        )
    return InvoiceOutput(
        id=invoice.id,
        card_id=card.id,
        card_name=card.name,
        cycle=invoice.cycle,
        closing_date=invoice.closing_date,
        due_date=invoice.due_date,
        amount_minor=str(amount),
        paid_minor=str(paid_total),
        outstanding_minor=str(balance),
        status=status,
        items=output_items,
        payments=[PaymentOutput.model_validate(payment) for payment in payments],
    )


@router.get("/cards", response_model=list[CardOutput])
def list_cards(session: SessionDep) -> list[Card]:
    return list(
        session.scalars(
            select(Card)
            .where(Card.user_id == owner_id(session))
            .order_by(Card.is_archived, Card.name, Card.id)
        )
    )


@router.post("/cards", response_model=CardOutput, status_code=201)
def create_card(payload: CardInput, session: SessionDep) -> Card:
    card = Card(**payload.model_dump())
    session.add(card)
    session.commit()
    return card


@router.put("/cards/{card_id}", response_model=CardOutput)
def update_card(card_id: int, payload: CardInput, session: SessionDep) -> Card:
    card = find_owned(session, Card, card_id)
    if card is None:
        raise HTTPException(404, "Cartão não encontrado.")
    for key, value in payload.model_dump().items():
        setattr(card, key, value)
    session.commit()
    return card


@router.post("/purchases", status_code=201)
def create_purchase(payload: PurchaseInput, session: SessionDep) -> dict[str, int]:
    plan = register_purchase(session, payload, today())
    session.commit()
    return {"id": plan.id}


@router.get("/invoices", response_model=list[InvoiceOutput])
def list_invoices(
    session: SessionDep,
    card_id: int | None = None,
    start: date | None = None,
    end: date | None = None,
) -> list[InvoiceOutput]:
    query = select(Invoice).where(Invoice.user_id == owner_id(session))
    if card_id is not None:
        query = query.where(Invoice.card_id == card_id)
    if start is not None:
        query = query.where(Invoice.due_date >= start)
    if end is not None:
        query = query.where(Invoice.due_date <= end)
    return [
        invoice_output(session, invoice)
        for invoice in session.scalars(
            query.order_by(Invoice.due_date, Invoice.card_id, Invoice.cycle)
        )
    ]


@router.post(
    "/invoices/{invoice_id}/payments", response_model=InvoiceOutput, status_code=201
)
def pay_invoice(
    invoice_id: int, payload: PaymentInput, session: SessionDep
) -> InvoiceOutput:
    invoice = find_owned(session, Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "Fatura não encontrada.")
    account = find_owned(session, Account, payload.account_id)
    if account is None or account.is_archived:
        raise HTTPException(422, "Selecione uma conta ativa para pagar a fatura.")
    if not account.opening_balance_date <= payload.paid_date <= today():
        raise HTTPException(422, "Use uma data entre o saldo inicial e hoje.")
    items = [item for item in invoice_items(session, invoice) if not item.cancelled]
    paid = allocations(session, items)
    eligible = [
        item
        for item in items
        if require_owned(session, Plan, item.plan_id).purchase_date <= payload.paid_date
    ]
    if payload.amount_minor > sum(
        item.amount_minor - paid[item.id] for item in eligible
    ):
        raise HTTPException(422, "O valor excede o saldo devido na data informada.")
    payment = Payment(invoice_id=invoice.id, **payload.model_dump())
    session.add(payment)
    session.flush()
    remaining = payload.amount_minor
    for item in eligible:
        amount = min(remaining, item.amount_minor - paid[item.id])
        if amount:
            session.add(
                Allocation(
                    invoice_id=invoice.id,
                    payment_id=payment.id,
                    installment_id=item.id,
                    amount_minor=amount,
                )
            )
            remaining -= amount
        if remaining == 0:
            break
    result = invoice_output(session, invoice)
    session.commit()
    return result


class ChangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["move", "cancel"]
    cycle: Annotated[date, Field(ge=date(1900, 1, 1), le=date(9998, 12, 1))] | None = (
        None
    )


class ChangeImpact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: int
    action: Literal["move", "cancel"]
    amount_minor: Amount
    old_cycle: date
    new_cycle: date | None
    old_closing_date: date
    new_closing_date: date | None
    old_due_date: date
    new_due_date: date | None
    old_remaining_minor: str
    new_remaining_minor: str | None


def change_impact(
    session: Session, item: Installment, payload: ChangeInput
) -> tuple[ChangeImpact, Invoice | None]:
    check_owner(session, item)
    invoice = require_owned(session, Invoice, item.invoice_id)
    plan = require_owned(session, Plan, item.plan_id)
    card = require_owned(session, Card, invoice.card_id)
    if item.cancelled or allocations(session, [item])[item.id]:
        raise HTTPException(
            409, "Uma parcela cancelada ou com pagamento alocado não pode ser alterada."
        )
    target = None
    if payload.action == "move":
        if (
            payload.cycle is None
            or payload.cycle.day != 1
            or payload.cycle == invoice.cycle
        ):
            raise HTTPException(422, "Selecione outro mês de fechamento.")
        target = invoice_for_cycle(session, card, payload.cycle)
        if (
            target.cycle < month_start(plan.purchase_date)
            or target.due_date < plan.purchase_date
        ):
            raise HTTPException(422, "Selecione um ciclo a partir do mês da compra.")
    elif invoice.due_date < today():
        raise HTTPException(
            422,
            "Somente parcelas com vencimento a partir de hoje podem ser canceladas.",
        )
    old = invoice_output(session, invoice)
    new_outstanding = None
    if target is not None:
        current = (
            int(invoice_output(session, target).outstanding_minor)
            if target.id is not None
            else 0
        )
        new_outstanding = str(current + item.amount_minor)
    return ChangeImpact(
        item_id=item.id,
        action=payload.action,
        amount_minor=item.amount_minor,
        old_cycle=invoice.cycle,
        new_cycle=target.cycle if target else None,
        old_closing_date=invoice.closing_date,
        new_closing_date=target.closing_date if target else None,
        old_due_date=invoice.due_date,
        new_due_date=target.due_date if target else None,
        old_remaining_minor=str(int(old.outstanding_minor) - item.amount_minor),
        new_remaining_minor=new_outstanding,
    ), target


class ConfirmChange(ChangeInput):
    confirmed_impact: ChangeImpact


@router.post("/installments/{item_id}/preview", response_model=ChangeImpact)
def preview_change(
    item_id: int, payload: ChangeInput, session: SessionDep
) -> ChangeImpact:
    item = find_owned(session, Installment, item_id)
    if item is None:
        raise HTTPException(404, "Parcela não encontrada.")
    return change_impact(session, item, payload)[0]


@router.post("/installments/{item_id}/change", response_model=ChangeImpact)
def apply_change(
    item_id: int, payload: ConfirmChange, session: SessionDep
) -> ChangeImpact:
    item = find_owned(session, Installment, item_id)
    if item is None:
        raise HTTPException(404, "Parcela não encontrada.")
    impact, target = change_impact(session, item, payload)
    if impact != payload.confirmed_impact:
        raise HTTPException(
            409, "O impacto mudou. Revise os valores antes de confirmar."
        )
    if target is None:
        item.cancelled = True
    else:
        session.add(target)
        session.flush()
        item.invoice_id = target.id
    session.commit()
    return impact


class ConfirmPurchaseEdit(PurchaseEdit):
    confirmed_impact: PurchaseImpact


@router.get("/purchases/{plan_id}", response_model=PurchaseView)
def get_purchase(plan_id: int, session: SessionDep) -> PurchaseView:
    plan = find_owned(session, Plan, plan_id)
    if plan is None:
        raise HTTPException(404, "Compra não encontrada.")
    return purchase_view(plan)


@router.post("/purchases/{plan_id}/preview", response_model=PurchaseImpact)
def preview_purchase_edit(
    plan_id: int, payload: PurchaseEdit, session: SessionDep
) -> PurchaseImpact:
    plan = find_owned(session, Plan, plan_id)
    if plan is None:
        raise HTTPException(404, "Compra não encontrada.")
    return purchase_edit_impact(session, plan, payload)[0]


@router.put("/purchases/{plan_id}", response_model=PurchaseView)
def update_purchase(
    plan_id: int, payload: ConfirmPurchaseEdit, session: SessionDep
) -> PurchaseView:
    plan = find_owned(session, Plan, plan_id)
    if plan is None:
        raise HTTPException(404, "Compra não encontrada.")
    edit = PurchaseEdit(**payload.model_dump(exclude={"confirmed_impact"}))
    result = edit_purchase(session, plan, edit, payload.confirmed_impact)
    session.commit()
    return result
