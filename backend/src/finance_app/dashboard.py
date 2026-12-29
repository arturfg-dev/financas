from calendar import monthrange
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from finance_app.categories import Category
from finance_app.credit.models import Card, Installment, Invoice, Payment, Plan
from finance_app.financial import SessionDep
from finance_app.ownership import owner_id
from finance_app.recurrence import Forecast, get_forecasts
from finance_app.transactions import Transaction


class Movement(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int | str
    kind: str
    description: str
    amount_minor: int
    category_id: int | None = None
    payment_method: str = "other"
    transaction_date: date
    settlement_date: date | None = None
    due_date: date | None = None
    status: str


class UpcomingInvoice(BaseModel):
    id: int
    card_name: str
    due_date: date
    outstanding_minor: str


class Metric(BaseModel):
    amount_minor: str
    transaction_ids: list[int | str]


class Bucket(BaseModel):
    key: str
    label: str
    metric: Metric
    percent: str
    plot_value: int


class Month(BaseModel):
    month: int
    income: Metric
    expense: Metric
    income_plot: int = 0
    expense_plot: int = 0


class Period(BaseModel):
    start: date
    end: date
    income: Metric
    expense: Metric
    investment_contribution: Metric
    investment_withdrawal: Metric
    net_investment: Metric
    operational_result: Metric
    result_after_investment: Metric
    cash_flow: Metric
    cash_income: Metric
    cash_expense: Metric
    cash_invoice_payment: Metric
    cash_contribution: Metric
    cash_withdrawal: Metric
    categories: list[Bucket]
    methods: list[Bucket]
    months: list[Month]
    upcoming_ids: list[int]
    upcoming_invoices: list[UpcomingInvoice]
    recurring_forecasts: list[Forecast]
    has_data: bool


class Dashboard(BaseModel):
    current: Period
    previous: Period | None
    transactions: list[Movement]


KINDS = ("income", "expense", "investment_contribution", "investment_withdrawal")
METHOD_LABELS = {
    "credit": "Crédito",
    "pix": "PIX",
    "debit": "Débito",
    "cash": "Dinheiro",
    "boleto": "Boleto",
    "bank_transfer": "Transferência",
    "other": "Outro",
}


def metric(items: list[Movement], signs: dict[str, int]) -> Metric:
    selected = [item for item in items if item.kind in signs]
    return Metric(
        amount_minor=str(
            sum(item.amount_minor * signs[item.kind] for item in selected)
        ),
        transaction_ids=[item.id for item in selected],
    )


def plot_ratio(value: int, maximum: int) -> int:
    if not value or not maximum:
        return 0
    return max(
        1,
        int(
            (Decimal(value) * 1_000_000 / Decimal(maximum)).quantize(
                Decimal(1), rounding=ROUND_HALF_UP
            )
        ),
    )


def bucketize(
    items: list[Movement], labels: dict[str, str], key_for: str
) -> list[Bucket]:
    groups: dict[str, list[Movement]] = {}
    for item in items:
        key = (
            str(getattr(item, key_for))
            if getattr(item, key_for) is not None
            else "none"
        )
        groups.setdefault(key, []).append(item)
    total = sum(item.amount_minor for item in items)
    buckets = []
    for key, group in groups.items():
        amount = sum(item.amount_minor for item in group)
        percent = (Decimal(amount) * 100 / Decimal(total)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        buckets.append(
            Bucket(
                key=key,
                label=labels.get(key, "Sem categoria"),
                metric=metric(group, {"expense": 1}),
                percent=str(percent),
                plot_value=plot_ratio(amount, total),
            )
        )
    return sorted(
        buckets,
        key=lambda entry: (-int(entry.metric.amount_minor), entry.label, entry.key),
    )


def credit_activity(
    session: Session, start: date, end: date
) -> tuple[list[Movement], list[Movement], list[UpcomingInvoice]]:
    invoice_rows = list(
        session.execute(
            select(Invoice, Card.name)
            .where(Invoice.user_id == owner_id(session))
            .join(
                Card, (Card.id == Invoice.card_id) & (Card.user_id == Invoice.user_id)
            )
            .where(Invoice.due_date.between(start, end))
            .order_by(Invoice.due_date, Invoice.id)
        )
    )
    invoice_ids = [invoice.id for invoice, _ in invoice_rows]
    items = session.execute(
        select(Installment, Plan, Invoice.due_date)
        .where(Installment.user_id == owner_id(session))
        .join(
            Plan,
            (Plan.id == Installment.plan_id) & (Plan.user_id == Installment.user_id),
        )
        .join(
            Invoice,
            (Invoice.id == Installment.invoice_id)
            & (Invoice.user_id == Installment.user_id),
        )
        .where(
            Installment.invoice_id.in_(invoice_ids), Installment.cancelled.is_(False)
        )
        .order_by(Installment.id)
    )
    credit = []
    outstanding = dict.fromkeys(invoice_ids, 0)
    for item, plan, due in items:
        credit.append(
            Movement(
                id=f"installment:{item.id}",
                kind="expense",
                description=f"{plan.description} ({item.number}/{plan.installment_count})",
                amount_minor=item.amount_minor,
                category_id=plan.category_id,
                payment_method="credit",
                transaction_date=plan.purchase_date,
                due_date=due,
                status="confirmed",
            )
        )
        outstanding[item.invoice_id] += item.amount_minor
    for payment in session.scalars(
        select(Payment)
        .where(Payment.user_id == owner_id(session))
        .where(Payment.invoice_id.in_(invoice_ids))
    ):
        outstanding[payment.invoice_id] -= payment.amount_minor
    upcoming = [
        UpcomingInvoice(
            id=invoice.id,
            card_name=name,
            due_date=invoice.due_date,
            outstanding_minor=str(outstanding[invoice.id]),
        )
        for invoice, name in invoice_rows
        if outstanding[invoice.id] > 0
    ]
    payments = [
        Movement(
            id=f"invoice-payment:{payment.id}",
            kind="invoice_payment",
            description=f"Pagamento de fatura · {name}",
            amount_minor=payment.amount_minor,
            transaction_date=payment.paid_date,
            settlement_date=payment.paid_date,
            due_date=due,
            status="settled",
        )
        for payment, name, due in session.execute(
            select(Payment, Card.name, Invoice.due_date)
            .where(Payment.user_id == owner_id(session))
            .join(
                Invoice,
                (Invoice.id == Payment.invoice_id)
                & (Invoice.user_id == Payment.user_id),
            )
            .join(
                Card, (Card.id == Invoice.card_id) & (Card.user_id == Invoice.user_id)
            )
            .where(Payment.paid_date.between(start, end))
        )
    ]
    return credit, payments, upcoming


def build_period(
    session: Session, start: date, end: date, annual: bool
) -> tuple[Period, list[Movement]]:
    items = [
        Movement.model_validate(item)
        for item in session.scalars(
            select(Transaction)
            .where(Transaction.user_id == owner_id(session))
            .where(
                or_(
                    Transaction.transaction_date.between(start, end),
                    Transaction.settlement_date.between(start, end),
                    Transaction.due_date.between(start, end),
                )
            )
            .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        )
    ]
    competence = [
        item
        for item in items
        if item.status == "settled"
        and start <= item.transaction_date <= end
        and item.kind in KINDS
    ]
    cash = [
        item
        for item in items
        if item.status == "settled"
        and item.settlement_date is not None
        and start <= item.settlement_date <= end
        and item.kind in KINDS
    ]
    credit, invoice_payments, upcoming_invoices = credit_activity(session, start, end)
    competence.extend(credit)
    cash.extend(invoice_payments)
    expense = [item for item in competence if item.kind == "expense"]
    labels = {
        str(category.id): category.name
        + (" (arquivada)" if category.is_archived else "")
        for category in session.scalars(
            select(Category).where(Category.user_id == owner_id(session))
        )
    }
    signs = {
        "income": 1,
        "expense": -1,
        "investment_contribution": -1,
        "investment_withdrawal": 1,
    }
    months: list[Month] = []
    if annual:
        for number in range(1, 13):
            selected = [
                item
                for item in competence
                if (
                    item.due_date
                    if item.payment_method == "credit" and item.due_date
                    else item.transaction_date
                ).month
                == number
            ]
            months.append(
                Month(
                    month=number,
                    income=metric(selected, {"income": 1}),
                    expense=metric(selected, {"expense": 1}),
                )
            )
        maximum = max(
            (
                int(m.amount_minor)
                for month in months
                for m in (month.income, month.expense)
            ),
            default=0,
        )
        for month in months:
            month.income_plot = plot_ratio(int(month.income.amount_minor), maximum)
            month.expense_plot = plot_ratio(int(month.expense.amount_minor), maximum)
    upcoming = [
        item.id
        for item in items
        if isinstance(item.id, int)
        and item.status in ("pending", "planned")
        and item.kind in ("income", "expense")
        and start <= (item.due_date or item.transaction_date) <= end
    ]
    period = Period(
        start=start,
        end=end,
        income=metric(competence, {"income": 1}),
        expense=metric(competence, {"expense": 1}),
        investment_contribution=metric(competence, {"investment_contribution": 1}),
        investment_withdrawal=metric(competence, {"investment_withdrawal": 1}),
        net_investment=metric(
            competence, {"investment_contribution": 1, "investment_withdrawal": -1}
        ),
        operational_result=metric(competence, {"income": 1, "expense": -1}),
        result_after_investment=metric(competence, signs),
        cash_flow=metric(cash, {**signs, "invoice_payment": -1}),
        cash_income=metric(cash, {"income": 1}),
        cash_expense=metric(cash, {"expense": 1}),
        cash_invoice_payment=metric(cash, {"invoice_payment": 1}),
        cash_contribution=metric(cash, {"investment_contribution": 1}),
        cash_withdrawal=metric(cash, {"investment_withdrawal": 1}),
        categories=bucketize(expense, labels, "category_id"),
        methods=bucketize(expense, METHOD_LABELS, "payment_method"),
        months=months,
        upcoming_ids=upcoming,
        upcoming_invoices=upcoming_invoices,
        recurring_forecasts=get_forecasts(session, start, end),
        has_data=bool(competence),
    )
    return period, items + credit + invoice_payments


def get_dashboard(session: Session, year: int, month: int | None) -> Dashboard:
    if month is None:
        start, end = date(year, 1, 1), date(year, 12, 31)
        previous_start, previous_end = date(year - 1, 1, 1), date(year - 1, 12, 31)
    else:
        start, end = date(year, month, 1), date(year, month, monthrange(year, month)[1])
        previous_year, previous_month = (
            (year - 1, 12) if month == 1 else (year, month - 1)
        )
        previous_start = date(previous_year, previous_month, 1)
        previous_end = date(
            previous_year, previous_month, monthrange(previous_year, previous_month)[1]
        )
    current, current_items = build_period(session, start, end, month is None)
    previous, previous_items = build_period(
        session, previous_start, previous_end, False
    )
    unique = {item.id: item for item in current_items + previous_items}
    return Dashboard(
        current=current,
        previous=previous if previous.has_data else None,
        transactions=sorted(
            unique.values(), key=lambda item: item.transaction_date, reverse=True
        ),
    )


router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("", response_model=Dashboard)
def dashboard(
    session: SessionDep,
    year: Annotated[int, Query(ge=2, le=9998)],
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
) -> Dashboard:
    return get_dashboard(session, year, month)
