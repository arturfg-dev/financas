from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    String,
    or_,
    select,
    text,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from finance_app.financial import SessionDep
from finance_app.ledger import account_effect
from finance_app.ownership import (
    Base,
    Owned,
    check_owner,
    find_owned,
    owner_id,
    owner_key,
)


def today() -> date:
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


class Account(Owned, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        owner_key(),
        {"sqlite_autoincrement": True},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(20))
    opening_balance_minor: Mapped[int | None] = mapped_column(BigInteger)
    opening_balance_date: Mapped[date] = mapped_column(Date)
    is_restricted: Mapped[bool] = mapped_column(Boolean, server_default=text("0"))
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)


class AccountInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["checking", "savings", "cash", "wallet", "other"]
    opening_balance_minor: StrictInt | None = Field(
        ge=-9_007_199_254_740_991, le=9_007_199_254_740_991
    )
    opening_balance_date: date
    is_restricted: StrictBool = False
    is_archived: StrictBool = False
    confirm_opening_change: StrictBool = False


class AccountOutput(AccountInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    balance_minor: str | None


def account_balance_at(
    account: Account, session: Session, reference: date
) -> int | None:
    from finance_app.credit.models import Payment
    from finance_app.transactions import Transaction

    check_owner(session, account)
    balance = account.opening_balance_minor
    if balance is not None and account.opening_balance_date <= reference:
        movements = session.scalars(
            select(Transaction)
            .where(Transaction.user_id == owner_id(session))
            .where(
                Transaction.status == "settled",
                Transaction.settlement_date >= account.opening_balance_date,
                Transaction.settlement_date <= reference,
                or_(
                    Transaction.account_id == account.id,
                    Transaction.destination_account_id == account.id,
                ),
            )
        )
        for movement in movements:
            balance += account_effect(
                movement.kind,
                movement.amount_minor,
                movement.destination_account_id == account.id,
            )
        balance -= sum(
            session.scalars(
                select(Payment.amount_minor)
                .where(Payment.user_id == owner_id(session))
                .where(
                    Payment.account_id == account.id,
                    Payment.paid_date.between(account.opening_balance_date, reference),
                )
            )
        )
    else:
        balance = None
    return balance


def account_output(account: Account, session: Session) -> AccountOutput:
    balance = account_balance_at(account, session, today())
    return AccountOutput(
        id=account.id,
        name=account.name,
        kind=account.kind,  # type: ignore[arg-type]
        opening_balance_minor=account.opening_balance_minor,
        opening_balance_date=account.opening_balance_date,
        is_archived=account.is_archived,
        is_restricted=account.is_restricted,
        balance_minor=str(balance) if balance is not None else None,
    )


router = APIRouter(prefix="/api/v1/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOutput])
def list_accounts(session: SessionDep) -> list[AccountOutput]:
    return [
        account_output(item, session)
        for item in session.scalars(
            select(Account)
            .where(Account.user_id == owner_id(session))
            .order_by(Account.id)
        )
    ]


@router.post("", response_model=AccountOutput, status_code=201)
def create_account(payload: AccountInput, session: SessionDep) -> AccountOutput:
    if payload.opening_balance_date > today():
        raise HTTPException(422, "A data do saldo inicial não pode estar no futuro.")
    account = Account(**payload.model_dump(exclude={"confirm_opening_change"}))
    session.add(account)
    session.commit()
    session.refresh(account)
    return account_output(account, session)


@router.put("/{account_id}", response_model=AccountOutput)
def update_account(
    account_id: int, payload: AccountInput, session: SessionDep
) -> AccountOutput:
    # Impede novas liquidações entre a verificação e a alteração do saldo inicial.
    account = find_owned(session, Account, account_id)
    if account is None:
        raise HTTPException(404, "Conta não encontrada.")
    if payload.opening_balance_date > today():
        raise HTTPException(422, "A data do saldo inicial não pode estar no futuro.")
    if (payload.opening_balance_minor, payload.opening_balance_date) != (
        account.opening_balance_minor,
        account.opening_balance_date,
    ):
        if not payload.confirm_opening_change:
            raise HTTPException(422, "Confirme a alteração do saldo inicial.")
        from finance_app.transactions import Transaction

        earlier = session.scalar(
            select(Transaction.id)
            .where(Transaction.user_id == owner_id(session))
            .where(
                or_(
                    Transaction.account_id == account_id,
                    Transaction.destination_account_id == account_id,
                ),
                Transaction.status == "settled",
                Transaction.settlement_date < payload.opening_balance_date,
            )
            .limit(1)
        )
        from finance_app.credit.models import Payment

        earlier_payment = session.scalar(
            select(Payment.id)
            .where(Payment.user_id == owner_id(session))
            .where(
                Payment.account_id == account_id,
                Payment.paid_date < payload.opening_balance_date,
            )
            .limit(1)
        )
        if earlier is not None or earlier_payment is not None:
            raise HTTPException(
                422, "A nova data não pode ser posterior a um lançamento liquidado."
            )
    for key, value in payload.model_dump(exclude={"confirm_opening_change"}).items():
        setattr(account, key, value)
    session.commit()
    session.refresh(account)
    return account_output(account, session)
