from dataclasses import dataclass


@dataclass(frozen=True)
class Totals:
    income: int = 0
    expense: int = 0
    investment_contribution: int = 0
    investment_withdrawal: int = 0


def account_effect(kind: str, amount: int, is_destination: bool = False) -> int:
    if kind == "transfer":
        return amount if is_destination else -amount
    return amount if kind in ("income", "investment_withdrawal") else -amount


def totals(items: list[tuple[str, int, str]]) -> Totals:
    sums = {
        "income": 0,
        "expense": 0,
        "investment_contribution": 0,
        "investment_withdrawal": 0,
    }
    for kind, amount, status in items:
        if status == "settled" and kind in sums:
            sums[kind] += amount
    return Totals(**sums)
