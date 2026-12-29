import csv
from collections.abc import Iterator
from datetime import date
from io import TextIOWrapper
from tempfile import SpooledTemporaryFile

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from finance_app.accounts import Account
from finance_app.categories import Category
from finance_app.credit.models import Card, Installment, Invoice, Payment, Plan
from finance_app.ownership import owner_id
from finance_app.transactions import Transaction

HEADER = (
    "origem",
    "id",
    "tipo",
    "descricao",
    "valor_centavos",
    "moeda",
    "status",
    "data_lancamento",
    "competencia",
    "vencimento",
    "liquidacao",
    "categoria",
    "metodo",
    "conta",
    "conta_destino",
    "cartao",
    "fatura_id",
    "plano_id",
    "parcela",
    "total_parcelas",
    "observacoes",
)


def spreadsheet_text(value: str | None) -> str:
    if value is None:
        return ""
    if value.startswith(("\t", "\n", "\r")) or value.lstrip().startswith(
        ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    ):
        return "'" + value
    return value


def competence(day: date) -> str:
    return day.isoformat()[:7]


def exported_rows(session: Session) -> Iterator[tuple[object, ...]]:
    destination = aliased(Account)
    transactions = (
        select(Transaction, Category.name, Account.name, destination.name)
        .where(Transaction.user_id == owner_id(session))
        .outerjoin(
            Category,
            (Category.id == Transaction.category_id)
            & (Category.user_id == Transaction.user_id),
        )
        .join(
            Account,
            (Account.id == Transaction.account_id)
            & (Account.user_id == Transaction.user_id),
        )
        .outerjoin(
            destination,
            (destination.id == Transaction.destination_account_id)
            & (destination.user_id == Transaction.user_id),
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
    )
    for item, category, account, destination_name in session.execute(
        transactions.execution_options(yield_per=500)
    ):
        yield (
            "lancamento",
            item.id,
            item.kind,
            spreadsheet_text(item.description),
            item.amount_minor,
            item.currency,
            item.status,
            item.transaction_date,
            competence(item.transaction_date),
            item.due_date,
            item.settlement_date,
            spreadsheet_text(category),
            item.payment_method,
            spreadsheet_text(account),
            spreadsheet_text(destination_name),
            None,
            None,
            None,
            None,
            None,
            spreadsheet_text(item.notes),
        )
    installments = (
        select(Installment, Plan, Invoice, Card.name, Category.name)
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
        .join(Card, (Card.id == Invoice.card_id) & (Card.user_id == Invoice.user_id))
        .outerjoin(
            Category,
            (Category.id == Plan.category_id) & (Category.user_id == Plan.user_id),
        )
        .order_by(Invoice.due_date.desc(), Installment.id.desc())
    )
    for part, plan, invoice, card, part_category in session.execute(
        installments.execution_options(yield_per=500)
    ):
        yield (
            "parcela_cartao",
            part.id,
            "expense",
            spreadsheet_text(plan.description),
            part.amount_minor,
            "BRL",
            "cancelled" if part.cancelled else "confirmed",
            plan.purchase_date,
            competence(invoice.due_date),
            invoice.due_date,
            None,
            spreadsheet_text(part_category),
            "credit",
            None,
            None,
            spreadsheet_text(card),
            invoice.id,
            plan.id,
            part.number,
            plan.installment_count,
            None,
        )
    payments = (
        select(Payment, Invoice, Card.name, Account.name)
        .where(Payment.user_id == owner_id(session))
        .join(
            Invoice,
            (Invoice.id == Payment.invoice_id) & (Invoice.user_id == Payment.user_id),
        )
        .join(Card, (Card.id == Invoice.card_id) & (Card.user_id == Invoice.user_id))
        .join(
            Account,
            (Account.id == Payment.account_id) & (Account.user_id == Payment.user_id),
        )
        .order_by(Payment.paid_date.desc(), Payment.id.desc())
    )
    for payment, paid_invoice, paid_card, payer in session.execute(
        payments.execution_options(yield_per=500)
    ):
        yield (
            "pagamento_fatura",
            payment.id,
            "invoice_payment",
            "Pagamento de fatura",
            payment.amount_minor,
            "BRL",
            "settled",
            payment.paid_date,
            None,
            paid_invoice.due_date,
            payment.paid_date,
            None,
            None,
            spreadsheet_text(payer),
            None,
            spreadsheet_text(paid_card),
            paid_invoice.id,
            None,
            None,
            None,
            None,
        )


def create_csv(session: Session) -> SpooledTemporaryFile[bytes]:
    # The response iterator owns this file after the database snapshot closes.
    output: SpooledTemporaryFile[bytes] = SpooledTemporaryFile(  # noqa: SIM115
        max_size=1024 * 1024, mode="w+b"
    )
    try:
        wrapper = TextIOWrapper(output, encoding="utf-8-sig", newline="")
        writer = csv.writer(wrapper, delimiter=";", quoting=csv.QUOTE_ALL)
        writer.writerow(HEADER)
        writer.writerows(exported_rows(session))
        wrapper.flush()
        wrapper.detach()
        output.seek(0)
    except BaseException:
        output.close()
        raise
    return output


def csv_chunks(output: SpooledTemporaryFile[bytes]) -> Iterator[bytes]:
    with output:
        while chunk := output.read(64 * 1024):
            yield chunk
