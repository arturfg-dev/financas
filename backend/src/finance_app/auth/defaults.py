from sqlalchemy.orm import Session

from finance_app.categories import Category
from finance_app.settings import Settings

EXPENSES = (
    "Moradia",
    "Mercado",
    "Alimentação fora",
    "Transporte",
    "Saúde",
    "Educação",
    "Lazer",
    "Compras",
    "Contas",
    "Assinaturas",
    "Viagens",
    "Impostos",
    "Outros",
)


def initialize_preferences(session: Session, user_id: int) -> None:
    """Add defaults inside the caller's sign-up transaction, never during reads."""
    if session.info.get("user_id") != user_id:
        raise ValueError("Sessão incompatível com o novo titular.")
    session.add(Settings(user_id=user_id))
    for kind, names in (("expense", EXPENSES), ("income", ("Salário", "Outros"))):
        for order, name in enumerate(names):
            session.add(
                Category(user_id=user_id, kind=kind, name=name, sort_order=order)
            )
