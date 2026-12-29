from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from finance_app.credit.service import PurchaseInput, register_purchase
from finance_app.ownership import check_owner
from finance_app.planning.models import ConversionItem, Scenario
from finance_app.planning.projection import comparison, scenario_purchase
from finance_app.planning.schemas import PaymentDate
from finance_app.transactions import Transaction, TransactionInput, validate_references


def commit_purchase(
    session: Session,
    scenario: Scenario,
    reference: date,
    confirmed_schedule: list[PaymentDate],
) -> None:
    check_owner(session, scenario)
    if scenario.converted_date is not None:
        return

    purchase = scenario_purchase(scenario)
    current = comparison(session, purchase, reference, reference)
    if not current.convertible:
        raise HTTPException(
            422,
            "Aguarde a data da compra e selecione uma conta sem restrição ou um cartão ativo, conforme a forma de pagamento.",
        )
    if current.schedule != confirmed_schedule:
        raise HTTPException(
            409,
            "O calendário de pagamentos mudou. Abra o cenário novamente antes de confirmar.",
        )
    if purchase.card_id is not None:
        plan = register_purchase(
            session,
            PurchaseInput(
                card_id=purchase.card_id,
                description=purchase.description,
                purchase_date=purchase.purchase_date,
                amount_minor=purchase.amount_minor - purchase.down_payment_minor,
                installment_count=purchase.installment_count,
            ),
            reference,
        )
        scenario.converted_plan_id = plan.id

    transactions = []
    for part in current.schedule:
        if part.cycle is not None:
            continue
        assert purchase.account_id is not None
        suffix = (
            " · Entrada"
            if part.kind == "down_payment"
            else (
                f" · {part.number}/{purchase.installment_count}"
                if purchase.installment_count > 1
                else ""
            )
        )
        values = TransactionInput(
            kind="expense",
            description=purchase.description + suffix,
            amount_minor=part.amount_minor,
            account_id=purchase.account_id,
            payment_method=purchase.payment_method,
            status="pending",
            transaction_date=part.due_date,
            due_date=part.due_date,
            notes=f"Compra datada de {purchase.purchase_date:%d/%m/%Y}, registrada a partir do cenário.",
        )
        validate_references(values, session)
        transaction = Transaction(**values.model_dump())
        session.add(transaction)
        transactions.append(transaction)
    session.flush()
    for position, item in enumerate(transactions):
        session.add(
            ConversionItem(
                user_id=scenario.user_id,
                scenario_id=scenario.id,
                position=position,
                historical_transaction_id=item.id,
                transaction_id=item.id,
            )
        )
    scenario.converted_date = reference
