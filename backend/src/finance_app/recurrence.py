from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    String,
    UniqueConstraint,
    select,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from finance_app.accounts import Account, today
from finance_app.calendar_rules import anchored_day, month_start
from finance_app.categories import Category
from finance_app.credit.models import Card
from finance_app.credit.service import Amount, PurchaseInput, register_purchase
from finance_app.financial import SessionDep
from finance_app.ownership import (
    Base,
    Owned,
    check_owner,
    find_owned,
    owned_reference,
    owner_id,
    owner_key,
)
from finance_app.transactions import (
    Method,
    Transaction,
    TransactionInput,
    validate_references,
)

Frequency = Literal["weekly", "fortnightly", "monthly", "yearly", "custom"]
State = Literal["active", "paused", "ended"]
BoundedDate = Annotated[date, Field(ge=date(1900, 1, 1), le=date(9980, 12, 31))]


class Rule(Owned, Base):
    __tablename__ = "recurring_rules"
    __table_args__ = (
        CheckConstraint(
            "(payment_method = 'credit' AND card_id IS NOT NULL AND account_id IS NULL AND kind = 'expense') OR (payment_method != 'credit' AND account_id IS NOT NULL AND card_id IS NULL)"
        ),
        owner_key(),
        owned_reference("account_id", "accounts"),
        owned_reference("card_id", "credit_cards"),
        owned_reference("category_id", "categories"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(String(200))
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    account_id: Mapped[int | None] = mapped_column(index=True)
    card_id: Mapped[int | None] = mapped_column(index=True)
    category_id: Mapped[int | None] = mapped_column(index=True)
    payment_method: Mapped[str] = mapped_column(String(20))
    start_date: Mapped[date]
    effective_from: Mapped[date]
    frequency: Mapped[str] = mapped_column(String(15))
    interval_days: Mapped[int | None]
    monthly_day: Mapped[int | None]
    state: Mapped[str] = mapped_column(String(10), index=True)
    variable: Mapped[bool]
    subscription: Mapped[bool]
    main_income: Mapped[bool]


class Occurrence(Owned, Base):
    __tablename__ = "recurring_occurrences"
    __table_args__ = (
        UniqueConstraint("rule_id", "scheduled_date"),
        CheckConstraint("transaction_id IS NULL OR plan_id IS NULL"),
        owner_key(),
        owned_reference("rule_id", "recurring_rules"),
        owned_reference("transaction_id", "transactions"),
        owned_reference("plan_id", "installment_plans"),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column()
    scheduled_date: Mapped[date] = mapped_column(index=True)
    transaction_id: Mapped[int | None] = mapped_column(unique=True)
    plan_id: Mapped[int | None] = mapped_column(unique=True)
    state: Mapped[str] = mapped_column(String(10))


class RuleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["income", "expense"]
    description: str = Field(min_length=1, max_length=200)
    amount_minor: Amount | None = None
    account_id: StrictInt | None = None
    card_id: StrictInt | None = None
    category_id: StrictInt | None = None
    payment_method: Method | Literal["credit"]
    start_date: BoundedDate
    frequency: Frequency = "monthly"
    interval_days: StrictInt | None = Field(default=None, ge=1, le=365)
    monthly_day: StrictInt | None = Field(default=None, ge=1, le=31)
    state: State = "active"
    variable: bool = False
    subscription: bool = False
    main_income: bool = False

    @model_validator(mode="after")
    def validate_schedule(self) -> "RuleInput":
        if (self.frequency == "custom") != (self.interval_days is not None):
            raise ValueError(
                "Informe o intervalo em dias para a frequência personalizada."
            )
        if self.monthly_day is not None and self.frequency != "monthly":
            raise ValueError("O dia do mês se aplica somente à frequência mensal.")
        if (self.subscription and self.kind != "expense") or (
            self.main_income and self.kind != "income"
        ):
            raise ValueError(
                "Assinatura é uma despesa e renda principal é uma receita."
            )
        if self.payment_method == "credit":
            if (
                self.kind != "expense"
                or self.card_id is None
                or self.account_id is not None
            ):
                raise ValueError(
                    "Uma despesa no crédito exige cartão sem conta bancária."
                )
        elif self.account_id is None or self.card_id is not None:
            raise ValueError("Selecione uma conta para esta forma de pagamento.")
        return self


class RuleOutput(RuleInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    next_date: date | None = None
    monthly_estimate_minor: str | None = None
    annual_estimate_minor: str | None = None


class Forecast(BaseModel):
    card_id: int | None
    rule_id: int
    description: str
    kind: str
    amount_minor: int | None
    scheduled_date: date
    variable: bool
    subscription: bool


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_minor: Amount
    settlement_date: date | None = None
    purchase_date: date | None = None


class OccurrenceOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    rule_id: int
    scheduled_date: date
    transaction_id: int | None
    plan_id: int | None
    state: str


def schedule(rule: Rule, start: date, end: date) -> list[date]:
    start = max(start, rule.start_date, rule.effective_from)
    if rule.state != "active" or start > end:
        return []
    if rule.frequency in ("monthly", "yearly"):
        step = 1 if rule.frequency == "monthly" else 12
        day = rule.monthly_day or rule.start_date.day
        months = (
            (start.year - rule.start_date.year) * 12
            + start.month
            - rule.start_date.month
        )
        offset = months // step * step
        result = []
        while (month := month_start(rule.start_date, offset)) <= end:
            occurrence = anchored_day(month, day)
            if start <= occurrence <= end:
                result.append(occurrence)
            offset += step
        return result
    interval = rule.interval_days or (7 if rule.frequency == "weekly" else 14)
    days = (start - rule.start_date).days
    offset = (days + interval - 1) // interval * interval
    return [
        rule.start_date + timedelta(days=delta)
        for delta in range(offset, (end - rule.start_date).days + 1, interval)
    ]


def get_forecasts(session: Session, start: date, end: date) -> list[Forecast]:
    acted = {
        (rule_id, scheduled_date)
        for rule_id, scheduled_date in session.execute(
            select(Occurrence.rule_id, Occurrence.scheduled_date)
            .where(Occurrence.user_id == owner_id(session))
            .where(Occurrence.scheduled_date.between(start, end))
        )
    }
    result = [
        Forecast(
            rule_id=rule.id,
            card_id=rule.card_id,
            description=rule.description,
            kind=rule.kind,
            amount_minor=rule.amount_minor,
            scheduled_date=day,
            variable=rule.variable,
            subscription=rule.subscription,
        )
        for rule in session.scalars(
            select(Rule)
            .where(Rule.user_id == owner_id(session))
            .where(Rule.state == "active")
        )
        for day in schedule(rule, start, end)
        if (rule.id, day) not in acted
    ]
    return sorted(result, key=lambda item: (item.scheduled_date, item.rule_id))


def rule_output(session: Session, rule: Rule) -> RuleOutput:
    check_owner(session, rule)
    result = RuleOutput.model_validate(rule)
    start = max(today(), rule.start_date)
    acted = set(
        session.scalars(
            select(Occurrence.scheduled_date)
            .where(Occurrence.user_id == owner_id(session))
            .where(Occurrence.rule_id == rule.id)
        )
    )
    # An acted occurrence can mask one candidate, so inspect at least one extra cycle.
    horizon = start + timedelta(
        days=min((date(9981, 12, 31) - start).days, 366 * (len(acted) + 1))
    )
    result.next_date = next(
        (day for day in schedule(rule, start, horizon) if day not in acted), None
    )
    if rule.subscription and rule.amount_minor is not None:
        counts = {"weekly": 52, "fortnightly": 26, "monthly": 12, "yearly": 1}
        count = (
            Decimal(365) / Decimal(rule.interval_days or 1)
            if rule.frequency == "custom"
            else Decimal(counts[rule.frequency])
        )
        annual = Decimal(rule.amount_minor) * count
        result.annual_estimate_minor = str(
            annual.quantize(Decimal(1), rounding=ROUND_HALF_UP)
        )
        result.monthly_estimate_minor = str(
            (annual / 12).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        )
    return result


def validate_rule(
    session: Session, payload: RuleInput, existing: Rule | None = None
) -> None:
    if existing is not None:
        check_owner(session, existing)
    if payload.card_id is not None:
        card = find_owned(session, Card, payload.card_id)
        if card is None or (
            card.is_archived and (existing is None or existing.card_id != card.id)
        ):
            raise HTTPException(422, "Selecione um cartão ativo.")
    else:
        account = find_owned(session, Account, payload.account_id)
        if account is None or (
            account.is_archived
            and (existing is None or existing.account_id != account.id)
        ):
            raise HTTPException(422, "Selecione uma conta ativa.")
    if payload.category_id is not None:
        category = find_owned(session, Category, payload.category_id)
        if (
            category is None
            or category.kind != payload.kind
            or (
                category.is_archived
                and (existing is None or existing.category_id != category.id)
            )
        ):
            raise HTTPException(422, "Selecione uma categoria válida para o tipo.")
    if payload.main_income and payload.state != "ended":
        query = (
            select(Rule.id)
            .where(Rule.user_id == owner_id(session))
            .where(Rule.main_income.is_(True), Rule.state != "ended")
        )
        if existing is not None:
            query = query.where(Rule.id != existing.id)
        if session.scalar(query.limit(1)) is not None:
            raise HTTPException(409, "Já existe uma regra de renda principal.")


router = APIRouter(prefix="/api/v1/recurring", tags=["recurring"])


@router.get("", response_model=list[RuleOutput])
def list_rules(session: SessionDep) -> list[RuleOutput]:
    return [
        rule_output(session, rule)
        for rule in session.scalars(
            select(Rule).where(Rule.user_id == owner_id(session)).order_by(Rule.id)
        )
    ]


@router.post("", response_model=RuleOutput, status_code=201)
def create_rule(payload: RuleInput, session: SessionDep) -> RuleOutput:
    validate_rule(session, payload)
    rule = Rule(**payload.model_dump(), effective_from=payload.start_date)
    session.add(rule)
    session.flush()
    result = rule_output(session, rule)
    session.commit()
    return result


@router.put("/{rule_id}", response_model=RuleOutput)
def update_rule(rule_id: int, payload: RuleInput, session: SessionDep) -> RuleOutput:
    rule = find_owned(session, Rule, rule_id)
    if rule is None:
        raise HTTPException(404, "Regra não encontrada.")
    validate_rule(session, payload, rule)
    fields = payload.model_dump()
    if any(getattr(rule, key) != value for key, value in fields.items()):
        rule.effective_from = max(today(), payload.start_date)
    for key, value in fields.items():
        setattr(rule, key, value)
    result = rule_output(session, rule)
    session.commit()
    return result


@router.get("/forecast", response_model=list[Forecast])
def forecast(
    session: SessionDep, start: BoundedDate, end: BoundedDate
) -> list[Forecast]:
    if end < start or (end - start).days > 366:
        raise HTTPException(422, "Escolha um período de até 367 dias.")
    return get_forecasts(session, start, end)


def act_on_occurrence(
    session: Session, rule_id: int, day: date, payload: Confirmation | None
) -> Occurrence:
    existing = session.scalar(
        select(Occurrence)
        .where(Occurrence.user_id == owner_id(session))
        .where(Occurrence.rule_id == rule_id, Occurrence.scheduled_date == day)
    )
    if existing is not None:
        return existing
    rule = find_owned(session, Rule, rule_id)
    if rule is None or not schedule(rule, day, day):
        raise HTTPException(422, "Esta data não é uma ocorrência ativa da regra.")
    occurrence = Occurrence(
        rule_id=rule.id, scheduled_date=day, state="skipped", transaction_id=None
    )
    if payload is not None:
        reference_date = today()
        if day > reference_date:
            raise HTTPException(422, "Confirme apenas ocorrências até hoje.")
        if rule.card_id is not None:
            if payload.purchase_date is None or payload.settlement_date is not None:
                raise HTTPException(422, "Informe a data da cobrança no cartão.")
            plan = register_purchase(
                session,
                PurchaseInput(
                    card_id=rule.card_id,
                    description=rule.description,
                    amount_minor=payload.amount_minor,
                    purchase_date=payload.purchase_date,
                    category_id=rule.category_id,
                ),
                reference_date,
            )
            occurrence.plan_id = plan.id
        else:
            if (
                rule.account_id is None
                or payload.settlement_date is None
                or payload.purchase_date is not None
            ):
                raise HTTPException(422, "Informe a conta e a data de liquidação.")
            if payload.settlement_date > reference_date:
                raise HTTPException(
                    422, "A data de liquidação não pode estar no futuro."
                )
            values = TransactionInput(
                kind="income" if rule.kind == "income" else "expense",
                description=rule.description,
                amount_minor=payload.amount_minor,
                account_id=rule.account_id,
                category_id=rule.category_id,
                payment_method=rule.payment_method,  # type: ignore[arg-type]
                transaction_date=day,
                due_date=day,
                settlement_date=payload.settlement_date,
                status="settled",
            )
            validate_references(values, session)
            transaction = Transaction(**values.model_dump())
            session.add(transaction)
            session.flush()
            occurrence.transaction_id = transaction.id
        occurrence.state = "confirmed"
    session.add(occurrence)
    session.commit()
    return occurrence


@router.post("/{rule_id}/occurrences/{day}/confirm", response_model=OccurrenceOutput)
def confirm_occurrence(
    rule_id: int, day: BoundedDate, payload: Confirmation, session: SessionDep
) -> Occurrence:
    return act_on_occurrence(session, rule_id, day, payload)


@router.post("/{rule_id}/occurrences/{day}/skip", response_model=OccurrenceOutput)
def skip_occurrence(rule_id: int, day: BoundedDate, session: SessionDep) -> Occurrence:
    return act_on_occurrence(session, rule_id, day, None)
