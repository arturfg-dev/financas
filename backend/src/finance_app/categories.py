from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, CheckConstraint, String, select
from sqlalchemy.orm import Mapped, mapped_column

from finance_app.financial import SessionDep
from finance_app.ownership import Base, Owned, find_owned, owner_id, owner_key


class Category(Owned, Base):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("kind IN ('income', 'expense')"),
        owner_key(),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(10))
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(default=0)


class CategoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["income", "expense"]
    is_archived: bool = False
    sort_order: int = Field(default=0, ge=0, le=2_147_483_647)


class CategoryOutput(CategoryInput):
    model_config = ConfigDict(from_attributes=True)
    id: int


router = APIRouter(prefix="/api/v1/categories", tags=["categories"])


class CategoryOrder(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ids: list[int]


@router.get("", response_model=list[CategoryOutput])
def list_categories(session: SessionDep) -> list[Category]:
    return list(
        session.scalars(
            select(Category)
            .where(Category.user_id == owner_id(session))
            .order_by(Category.sort_order, Category.id)
        )
    )


@router.post("", response_model=CategoryOutput, status_code=201)
def create_category(payload: CategoryInput, session: SessionDep) -> Category:
    category = Category(**payload.model_dump())
    session.add(category)
    session.commit()
    session.refresh(category)
    return category


@router.put("/order", response_model=list[CategoryOutput])
def reorder_categories(payload: CategoryOrder, session: SessionDep) -> list[Category]:
    categories = list(
        session.scalars(select(Category).where(Category.user_id == owner_id(session)))
    )
    by_id = {category.id: category for category in categories}
    if len(payload.ids) != len(by_id) or set(payload.ids) != set(by_id):
        raise HTTPException(
            status_code=422, detail="A ordem deve incluir todas as categorias."
        )
    for index, category_id in enumerate(payload.ids):
        by_id[category_id].sort_order = index
    session.commit()
    return [by_id[category_id] for category_id in payload.ids]


@router.put("/{category_id}", response_model=CategoryOutput)
def update_category(
    category_id: int, payload: CategoryInput, session: SessionDep
) -> Category:
    # Impede novos lançamentos entre a verificação e a alteração da categoria.
    category = find_owned(session, Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Categoria não encontrada.")
    if payload.kind != category.kind:
        from finance_app.transactions import Transaction

        if (
            session.scalar(
                select(Transaction.id)
                .where(Transaction.user_id == owner_id(session))
                .where(Transaction.category_id == category_id)
                .limit(1)
            )
            is not None
        ):
            raise HTTPException(
                status_code=422,
                detail="Não é possível alterar o tipo de uma categoria com lançamentos.",
            )
    for key, value in payload.model_dump().items():
        setattr(category, key, value)
    session.commit()
    session.refresh(category)
    return category
