from datetime import date, timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from finance_app.accounts import Account, account_balance_at
from finance_app.calendar_rules import anchored_day, month_start
from finance_app.credit.models import Card, Installment, Invoice, Payment
from finance_app.credit.service import (
    first_cycle,
    invoice_for_cycle,
    planned_installments,
    split_amount,
)
from finance_app.ledger import account_effect
from finance_app.ownership import check_owner, find_owned, owner_id, require_owned
from finance_app.planning.models import Scenario
from finance_app.planning.schemas import (
    Balance,
    Comparison,
    Horizon,
    Line,
    Month,
    PaymentDate,
    Projection,
    Purchase,
)
from finance_app.recurrence import Rule, get_forecasts
from finance_app.settings import Settings
from finance_app.transactions import Transaction


def scenario_purchase(scenario: Scenario) -> Purchase:
    return Purchase.model_validate(scenario, from_attributes=True)


def payment_schedule(session: Session, purchase: Purchase) -> list[PaymentDate]:
    if (
        purchase.account_id is not None
        and find_owned(session, Account, purchase.account_id) is None
    ):
        raise HTTPException(422, "Selecione uma conta válida.")
    result = []
    if purchase.down_payment_minor:
        result.append(
            PaymentDate(
                kind="down_payment",
                number=0,
                due_date=purchase.purchase_date,
                amount_minor=purchase.down_payment_minor,
            )
        )
    balance = purchase.amount_minor - purchase.down_payment_minor
    if purchase.card_id is not None:
        card = find_owned(session, Card, purchase.card_id)
        if card is None:
            raise HTTPException(422, "Selecione um cartão válido.")
        result.extend(
            PaymentDate(
                kind="installment",
                number=index,
                due_date=invoice.due_date,
                amount_minor=amount,
                cycle=invoice.cycle,
            )
            for index, (invoice, amount) in enumerate(
                planned_installments(
                    session,
                    card,
                    purchase.purchase_date,
                    balance,
                    purchase.installment_count,
                ),
                1,
            )
        )
    else:
        anchor = purchase.first_due_date or purchase.purchase_date
        result.extend(
            PaymentDate(
                kind="installment",
                number=index + 1,
                due_date=anchored_day(month_start(anchor, index), anchor.day),
                amount_minor=part,
            )
            for index, part in enumerate(
                split_amount(balance, purchase.installment_count)
            )
        )
    return result


def cash_effect(transaction: Transaction, eligible: set[int]) -> int:
    if transaction.kind == "transfer":
        return (
            transaction.amount_minor
            if transaction.destination_account_id in eligible
            else 0
        ) - (transaction.amount_minor if transaction.account_id in eligible else 0)
    return (
        account_effect(transaction.kind, transaction.amount_minor)
        if transaction.account_id in eligible
        else 0
    )


def realized_flows(
    session: Session, reference: date, eligible: set[int]
) -> tuple[int, int]:
    start = month_start(reference)
    effects = [
        cash_effect(item, eligible)
        for item in session.scalars(
            select(Transaction)
            .where(Transaction.user_id == owner_id(session))
            .where(
                Transaction.status == "settled",
                Transaction.settlement_date.between(start, reference),
            )
        )
    ]
    effects.extend(
        -amount
        for amount in session.scalars(
            select(Payment.amount_minor)
            .where(Payment.user_id == owner_id(session))
            .where(
                Payment.paid_date.between(start, reference),
                Payment.account_id.in_(eligible),
            )
        )
    )
    return sum(amount for amount in effects if amount > 0), -sum(
        amount for amount in effects if amount < 0
    )


def invoice_lines(session: Session, reference: date, end: date) -> list[Line]:
    rows = list(
        session.execute(
            select(Invoice, Card.name)
            .where(Invoice.user_id == owner_id(session))
            .join(
                Card, (Card.id == Invoice.card_id) & (Card.user_id == Invoice.user_id)
            )
            .where(
                Invoice.due_date <= end,
                Invoice.id.in_(
                    select(Installment.invoice_id)
                    .where(Installment.user_id == owner_id(session))
                    .where(Installment.cancelled.is_(False))
                ),
            )
        )
    )
    # Accumulate in Python to preserve integer precision even above SQLite's SUM limit.
    balances = dict.fromkeys((invoice.id for invoice, _ in rows), 0)
    for invoice_id, amount in session.execute(
        select(Installment.invoice_id, Installment.amount_minor)
        .where(Installment.user_id == owner_id(session))
        .where(Installment.invoice_id.in_(balances), Installment.cancelled.is_(False))
    ):
        balances[invoice_id] += amount
    for invoice_id, amount in session.execute(
        select(Payment.invoice_id, Payment.amount_minor)
        .where(Payment.user_id == owner_id(session))
        .where(
            Payment.invoice_id.in_(balances),
            Payment.paid_date <= reference,
        )
    ):
        balances[invoice_id] -= amount
    return [
        Line(
            source="invoice",
            description=f"Fatura · {name}",
            direction="out",
            amount_minor=str(balances[invoice.id]),
            original_date=invoice.due_date,
            projected_date=max(reference, invoice.due_date),
            overdue=invoice.due_date < reference,
        )
        for invoice, name in rows
        if balances[invoice.id] > 0
    ]


def commitment_lines(
    session: Session, reference: date, end: date, eligible: set[int]
) -> list[Line]:
    lines = []
    commitments = session.scalars(
        select(Transaction)
        .where(Transaction.user_id == owner_id(session))
        .where(
            Transaction.status.in_(("pending", "planned")),
            func.coalesce(Transaction.due_date, Transaction.transaction_date) <= end,
        )
    )
    for item in commitments:
        amount = cash_effect(item, eligible)
        if item.kind == "transfer" and amount == 0:
            continue
        restricted = item.account_id not in eligible and item.kind != "transfer"
        if restricted:
            amount = account_effect(item.kind, item.amount_minor)
        due = item.due_date or item.transaction_date
        lines.append(
            Line(
                source="commitment",
                description=item.description,
                direction="in" if amount > 0 else "out",
                amount_minor=str(abs(amount)),
                original_date=due,
                projected_date=max(reference, due),
                overdue=due < reference,
                estimated=item.status == "planned" or (amount > 0 and due < reference),
                restricted=restricted,
            )
        )
    return lines


def forecast_lines(
    session: Session,
    reference: date,
    end: date,
    eligible: set[int],
    assumptions: list[str],
    gaps: list[str],
) -> list[Line]:
    rules = {
        rule.id: rule
        for rule in session.scalars(
            select(Rule).where(Rule.user_id == owner_id(session))
        )
    }
    lines = []
    for item in get_forecasts(session, reference, end):
        rule = rules[item.rule_id]
        due = item.scheduled_date
        restricted = rule.account_id not in eligible and rule.card_id is None
        if rule.card_id is not None:
            card = require_owned(session, Card, rule.card_id)
            due = invoice_for_cycle(
                session, card, first_cycle(session, card, due)
            ).due_date
        if due <= end:
            lines.append(
                Line(
                    source="main_income" if rule.main_income else "recurring",
                    description=item.description,
                    direction="in" if item.kind == "income" else "out",
                    amount_minor=str(item.amount_minor)
                    if item.amount_minor is not None
                    else None,
                    original_date=due,
                    projected_date=due,
                    estimated=True,
                    restricted=restricted,
                )
            )
    if any(rule.main_income for rule in rules.values()):
        assumptions.append(
            "A regra de renda principal tem precedência sobre o onboarding. Regras pausadas ou encerradas suspendem essa previsão."
        )
        return lines
    settings = session.scalars(
        select(Settings).where(Settings.user_id == owner_id(session))
    ).one()
    if settings.income_day_mode == "irregular" or (
        settings.main_income_day is None
        and settings.main_income_amount_minor is not None
    ):
        gaps.append(
            "Renda principal sem data de recebimento definida. Nenhuma entrada foi estimada para ela."
        )
    if settings.main_income_day is None:
        return lines
    assumptions.append(
        "Renda principal mensal pelas preferências, a partir de hoje. Para vincular recebimentos confirmados à previsão, configure a regra de renda principal."
    )
    if settings.main_income_variable:
        assumptions.append(
            "O valor informado para a renda principal variável é uma estimativa."
        )
    for offset in range(
        (end.year - reference.year) * 12 + end.month - reference.month + 1
    ):
        due = anchored_day(month_start(reference, offset), settings.main_income_day)
        if reference <= due <= end:
            lines.append(
                Line(
                    source="main_income",
                    description=settings.main_income_name or "Renda principal",
                    direction="in",
                    amount_minor=str(settings.main_income_amount_minor)
                    if settings.main_income_amount_minor is not None
                    else None,
                    original_date=due,
                    projected_date=due,
                    estimated=True,
                )
            )
    return lines


def comparison(
    session: Session,
    purchase: Purchase,
    reference: date,
    end: date,
    name: str | None = None,
) -> Comparison:
    schedule = payment_schedule(session, purchase)
    card = (
        find_owned(session, Card, purchase.card_id)
        if purchase.card_id is not None
        else None
    )
    account = (
        find_owned(session, Account, purchase.account_id)
        if purchase.account_id is not None
        else None
    )
    restricted = account is not None and account.is_restricted
    # The comparison always shows the cost of the hypothetical purchase. The selected
    # source account matters for eligibility of conversion and for the stated assumptions.
    return Comparison(
        scenario_name=name,
        purchase=purchase,
        schedule=schedule,
        remaining_after_horizon_minor=str(
            sum(item.amount_minor for item in schedule if item.due_date > end)
        ),
        convertible=(
            card is None
            or (purchase.purchase_date <= reference and not card.is_archived)
        )
        and (
            (card is not None and not purchase.down_payment_minor)
            or (account is not None and not account.is_archived and not restricted)
        ),
        lines=[
            Line(
                source="purchase",
                description=purchase.description,
                direction="out",
                amount_minor=str(item.amount_minor),
                original_date=item.due_date,
                projected_date=max(item.due_date, reference),
                estimated=True,
            )
            for item in schedule
            if item.due_date <= end
        ],
    )


def balance_alert(
    value: int | None, threshold: int
) -> Literal["negative", "below_threshold"] | None:
    if value is None:
        return None
    if value < 0:
        return "negative"
    return "below_threshold" if value < threshold else None


def monthly_results(
    reference: date,
    horizon: Horizon,
    opening: int | None,
    lines: list[Line],
    purchase: Comparison | None,
    threshold: int,
) -> list[Month]:
    results = []
    balance = opening
    cumulative_cost = 0
    for offset in range(horizon):
        start = month_start(reference, offset)
        end = month_start(reference, offset + 1)
        inflows = outflows = 0
        for line in lines:
            if (
                start <= line.projected_date < end
                and line.amount_minor is not None
                and not line.restricted
            ):
                if line.direction == "in":
                    inflows += int(line.amount_minor)
                else:
                    outflows += int(line.amount_minor)
        cost = sum(
            int(line.amount_minor or 0)
            for line in (purchase.lines if purchase else [])
            if start <= line.projected_date < end
        )
        cumulative_cost += cost
        if balance is not None:
            balance += inflows - outflows
        with_purchase = balance - cumulative_cost if balance is not None else None
        results.append(
            Month(
                month=start,
                inflows_minor=str(inflows),
                outflows_minor=str(outflows),
                base_balance_minor=str(balance) if balance is not None else None,
                purchased_balance_minor=str(with_purchase)
                if with_purchase is not None
                else None,
                purchase_outflow_minor=str(cost),
                difference_minor=str(-cumulative_cost),
                base_alert=balance_alert(balance, threshold),
                purchase_alert=balance_alert(with_purchase, threshold),
            )
        )
    return results


def project(
    session: Session,
    reference: date,
    horizon: Horizon,
    threshold: int,
    purchase: Purchase | None = None,
    alternate: Scenario | None = None,
) -> Projection:
    if alternate is not None:
        check_owner(session, alternate)
    end = month_start(reference, horizon) - timedelta(days=1)
    accounts = list(
        session.scalars(
            select(Account)
            .where(Account.user_id == owner_id(session))
            .order_by(Account.id)
        )
    )
    eligible = {account.id for account in accounts if not account.is_restricted}
    balances = []
    gaps = []
    assumptions = [
        "O horizonte começa no mês atual. Liquidações até hoje já estão nos saldos das contas.",
        "Vencidos registrados entram pelo saldo restante na data de referência. Previsões recorrentes começam hoje e dependem de confirmação.",
        "A projeção agrega contas sem restrição, inclusive arquivadas, e separa as contas de benefícios. A hipótese de compra incide sobre esse caixa disponível.",
    ]
    if not eligible:
        gaps.append(
            "Nenhuma conta sem restrição está cadastrada para calcular o saldo."
        )
    for account in accounts:
        amount = account_balance_at(account, session, reference)
        balances.append(
            Balance(
                account_id=account.id,
                name=account.name,
                amount_minor=str(amount) if amount is not None else None,
                restricted=account.is_restricted,
            )
        )
        if amount is None and not account.is_restricted:
            gaps.append(f"Saldo inicial desconhecido · {account.name}.")
    known = [
        int(item.amount_minor)
        for item in balances
        if not item.restricted and item.amount_minor is not None
    ]
    opening = sum(known) if known else None
    inflows, outflows = realized_flows(session, reference, eligible)
    lines = (
        commitment_lines(session, reference, end, eligible)
        + invoice_lines(session, reference, end)
        + forecast_lines(session, reference, end, eligible, assumptions, gaps)
    )
    lines.sort(
        key=lambda line: (line.projected_date, line.original_date, line.description)
    )
    if not any(line.direction == "in" and not line.restricted for line in lines):
        gaps.append(
            "Nenhuma entrada futura conhecida neste horizonte. Confira as previsões de renda."
        )
    unknown = sorted(
        {
            line.description
            for line in lines
            if line.amount_minor is None and not line.restricted
        }
    )
    gaps.extend(
        f"Valor previsto desconhecido · {description}." for description in unknown
    )
    hypothesis = (
        comparison(session, purchase, reference, end) if purchase is not None else None
    )
    alternative = (
        comparison(
            session, scenario_purchase(alternate), reference, end, alternate.name
        )
        if alternate
        else None
    )
    return Projection(
        reference_date=reference,
        end_date=end,
        complete=not gaps,
        opening_minor=str(opening) if opening is not None else None,
        realized_inflows_minor=str(inflows),
        realized_outflows_minor=str(outflows),
        alert_threshold_minor=str(threshold),
        balances=balances,
        gaps=gaps,
        assumptions=assumptions,
        lines=lines,
        months=monthly_results(
            reference, horizon, opening, lines, hypothesis, threshold
        ),
        purchase=hypothesis,
        alternative=alternative,
        alternative_months=monthly_results(
            reference, horizon, opening, lines, alternative, threshold
        )
        if alternative
        else None,
    )
