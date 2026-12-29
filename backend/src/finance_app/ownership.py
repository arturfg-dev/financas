"""Persistence constraints shared by the financial models."""

from sqlalchemy import (
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    inspect,
    select,
)
from sqlalchemy.orm import (
    Mapped,
    ORMExecuteState,
    Session,
    mapped_column,
    with_loader_criteria,
)

from finance_app.auth.models import Base

__all__ = ["Base", "Owned", "assign_owner", "owned_reference", "owner_key"]


class Owned:
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


def owned_reference(
    column: str, parent: str, discriminator: str | None = None
) -> ForeignKeyConstraint:
    keys = ["user_id"]
    if discriminator:
        keys.append(discriminator)
    return ForeignKeyConstraint(
        [*keys, column], [f"{parent}.{key}" for key in [*keys, "id"]]
    )


def owner_key() -> UniqueConstraint:
    return UniqueConstraint("user_id", "id")


def owner_id(session: Session) -> int:
    owner = session.info.get("user_id")
    if type(owner) is not int or owner <= 0:
        raise ValueError("Titular ausente ou incompatível.")
    return owner


def check_owner(session: Session, item: Owned) -> None:
    if item.user_id != owner_id(session):
        raise ValueError("Titular incompatível.")


def find_owned[T: Owned](session: Session, model: type[T], key: int | None) -> T | None:
    # Session.get can return a cached object without issuing a query.
    (primary_key,) = inspect(model).primary_key
    return session.scalars(
        select(model).where(model.user_id == owner_id(session), primary_key == key)
    ).one_or_none()


def require_owned[T: Owned](session: Session, model: type[T], key: int) -> T:
    item = find_owned(session, model, key)
    if item is None:
        raise ValueError("Referência financeira inválida.")
    return item


def scope_reads(state: ORMExecuteState) -> None:
    # count(*) and subqueries may have no result mapper. Apply the criterion
    # to every SELECT in a scoped session, including such aggregate statements.
    if not (state.is_select and "user_id" in state.session.info):
        mappers = state.all_mappers
        if state.is_select and not mappers:
            raise ValueError("Consulta sem contexto ou entidade identificável.")
        if not any(issubclass(mapper.class_, Owned) for mapper in mappers):
            return
    owner = owner_id(state.session)
    if not state.is_select:
        raise ValueError("Alterações financeiras em lote exigem validação individual.")
    state.statement = state.statement.options(
        with_loader_criteria(
            Owned, lambda model: model.user_id == owner, include_aliases=True
        )
    )


def assign_owner(session: Session, flush_context: object, instances: object) -> None:
    for item in session.new:
        if isinstance(item, Owned):
            if item.user_id is not None:
                check_owner(session, item)
            item.user_id = owner_id(session)
    for item in session.dirty.union(session.deleted):
        if isinstance(item, Owned):
            if inspect(item).attrs.user_id.history.has_changes():
                raise ValueError("O titular é imutável.")
            check_owner(session, item)
