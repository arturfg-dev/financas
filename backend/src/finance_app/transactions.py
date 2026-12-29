from dataclasses import asdict
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator
from sqlalchemy import (
    BigInteger,
    Date,
    String,
    or_,
    select,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from finance_app.accounts import Account, today
from finance_app.categories import Category
from finance_app.financial import SessionDep
from finance_app.identifiers import financial_id
from finance_app.ledger import totals
from finance_app.ownership import (
    Base,
    Owned,
    check_owner,
    find_owned,
    owned_reference,
    owner_id,
    owner_key,
)

Kind = Literal[
    "income", "expense", "investment_contribution", "investment_withdrawal", "transfer"
]
Status = Literal["planned", "pending", "settled", "cancelled"]
Method = Literal["pix", "debit", "cash", "boleto", "bank_transfer", "other"]


class Transaction(Owned, Base):
    __tablename__ = "transactions"
    __table_args__ = (
        owner_key(),
        owned_reference("account_id", "accounts"),
        owned_reference("destination_account_id", "accounts"),
        owned_reference("category_id", "categories"),
    )
    id: Mapped[int] = mapped_column(
        primary_key=True, default=financial_id("transactions")
    )
    kind: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(String(200))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    account_id: Mapped[int] = mapped_column()
    destination_account_id: Mapped[int | None] = mapped_column()
    category_id: Mapped[int | None] = mapped_column()
    payment_method: Mapped[str] = mapped_column(String(20))
    transaction_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    settlement_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20))
    notes: Mapped[str | None] = mapped_column(String(1000))


class TransactionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Kind
    description: str = Field(min_length=1, max_length=200)
    amount_minor: StrictInt = Field(gt=0, le=9_007_199_254_740_991)
    currency: Literal["BRL"] = "BRL"
    account_id: StrictInt
    destination_account_id: StrictInt | None = None
    category_id: StrictInt | None = None
    payment_method: Method
    transaction_date: date
    due_date: date | None = None
    settlement_date: date | None = None
    status: Status
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_fields(self) -> "TransactionInput":
        if self.kind == "transfer":
            if (
                self.destination_account_id is None
                or self.destination_account_id == self.account_id
                or self.category_id is not None
            ):
                raise ValueError(
                    "Transferência exige contas distintas e não possui categoria."
                )
        elif self.destination_account_id is not None:
            raise ValueError("Conta de destino é exclusiva de transferências.")
        if (
            self.kind in ("investment_contribution", "investment_withdrawal")
            and self.category_id is not None
        ):
            raise ValueError("Investimentos não usam categoria de consumo.")
        if (self.status == "settled") != (self.settlement_date is not None):
            raise ValueError(
                "Informe a data de liquidação somente para lançamento liquidado."
            )
        if self.settlement_date and self.settlement_date > today():
            raise ValueError("A data de liquidação não pode estar no futuro.")
        return self


class TransactionOutput(TransactionInput):
    model_config = ConfigDict(from_attributes=True)
    id: int


class TransactionList(BaseModel):
    items: list[TransactionOutput]
    totals_minor: dict[str, str]


def validate_references(
    payload: TransactionInput, session: Session, existing: Transaction | None = None
) -> None:
    if existing is not None:
        check_owner(session, existing)
    for field in ("account_id", "destination_account_id"):
        account_id = getattr(payload, field)
        if account_id is None:
            continue
        account = find_owned(session, Account, account_id)
        if account is None or (
            account.is_archived
            and (existing is None or getattr(existing, field) != account_id)
        ):
            raise HTTPException(422, "Selecione uma conta ativa válida.")
        if (
            payload.settlement_date
            and payload.settlement_date < account.opening_balance_date
        ):
            raise HTTPException(
                422, "A liquidação não pode ser anterior ao saldo inicial da conta."
            )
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


router = APIRouter(prefix="/api/v1/transactions", tags=["transactions"])


@router.get("", response_model=TransactionList)
def list_transactions(
    session: SessionDep,
    start: date | None = None,
    end: date | None = None,
    kind: Kind | None = None,
    category_id: int | None = None,
    account_id: int | None = None,
    status: Status | None = None,
    payment_method: Method | None = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> TransactionList:
    query = select(Transaction).where(Transaction.user_id == owner_id(session))
    if start:
        query = query.where(Transaction.transaction_date >= start)
    if end:
        query = query.where(Transaction.transaction_date <= end)
    if start and end and start > end:
        raise HTTPException(422, "O início do período deve anteceder o fim.")
    if kind:
        query = query.where(Transaction.kind == kind)
    if category_id is not None:
        query = query.where(Transaction.category_id == category_id)
    if account_id is not None:
        query = query.where(
            or_(
                Transaction.account_id == account_id,
                Transaction.destination_account_id == account_id,
            )
        )
    if status:
        query = query.where(Transaction.status == status)
    if payment_method:
        query = query.where(Transaction.payment_method == payment_method)
    if search:
        query = query.where(Transaction.description.icontains(search, autoescape=True))
    items = list(
        session.scalars(
            query.order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        )
    )
    values = totals([(item.kind, item.amount_minor, item.status) for item in items])
    return TransactionList(
        items=[TransactionOutput.model_validate(item) for item in items],
        totals_minor={key: str(value) for key, value in asdict(values).items()},
    )


@router.post("", response_model=TransactionOutput, status_code=201)
def create_transaction(payload: TransactionInput, session: SessionDep) -> Transaction:
    # Serializa validação de referências com alterações de contas e categorias.
    validate_references(payload, session)
    item = Transaction(**payload.model_dump())
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.put("/{transaction_id}", response_model=TransactionOutput)
def update_transaction(
    transaction_id: int, payload: TransactionInput, session: SessionDep
) -> Transaction:
    item = find_owned(session, Transaction, transaction_id)
    if item is None:
        raise HTTPException(404, "Lançamento não encontrado.")
    validate_references(payload, session, item)
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    session.commit()
    session.refresh(item)
    return item


@router.delete("/{transaction_id}", status_code=204)
def delete_transaction(transaction_id: int, session: SessionDep) -> Response:
    from finance_app.recurrence import Occurrence

    item = find_owned(session, Transaction, transaction_id)
    if item is None:
        raise HTTPException(404, "Lançamento não encontrado.")
    occurrence = session.scalar(
        select(Occurrence)
        .where(Occurrence.user_id == owner_id(session))
        .where(Occurrence.transaction_id == item.id)
    )
    if occurrence is not None:
        occurrence.state = "cancelled"
    session.delete(item)
    session.commit()
    return Response(status_code=204)
