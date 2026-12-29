from datetime import date
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)

from finance_app.credit.service import Amount
from finance_app.transactions import Method

Horizon = Literal[3, 6, 12]
Name = Annotated[str, Field(min_length=1, max_length=100)]
NonNegativeAmount = Annotated[StrictInt, Field(ge=0, le=9_007_199_254_740_991)]


class Purchase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    description: str = Field(min_length=1, max_length=180)
    amount_minor: Amount
    purchase_date: Annotated[date, Field(ge=date(1900, 1, 1), le=date(9980, 12, 31))]
    installment_count: StrictInt = Field(default=1, ge=1, le=120)
    first_due_date: Annotated[date, Field(le=date(9980, 12, 31))] | None = None
    down_payment_minor: NonNegativeAmount = 0
    account_id: StrictInt | None = None
    card_id: StrictInt | None = None
    payment_method: Method = "pix"

    @model_validator(mode="after")
    def validate_purchase(self) -> "Purchase":
        if self.amount_minor - self.down_payment_minor < self.installment_count:
            raise ValueError(
                "Cada parcela deve ter pelo menos um centavo após a entrada."
            )
        if self.installment_count == 1 and self.down_payment_minor:
            raise ValueError("Use entrada somente para compra parcelada.")
        if self.first_due_date is not None and (
            self.card_id is not None
            or self.installment_count == 1
            or self.first_due_date < self.purchase_date
        ):
            raise ValueError(
                "Informe a primeira data somente para parcelamento sem cartão, a partir da compra."
            )
        return self


class SimulationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    horizon_months: Horizon
    alert_threshold_minor: NonNegativeAmount = 0
    purchase: Purchase
    comparison_id: StrictInt | None = None


class ScenarioInput(Purchase):
    name: Name
    horizon_months: Horizon
    alert_threshold_minor: NonNegativeAmount = 0


class RenameInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Name


class ScenarioOutput(ScenarioInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    converted_date: date | None
    converted_plan_id: int | None
    converted_transaction_ids: list[int]


class PaymentDate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["down_payment", "installment"]
    number: StrictInt
    due_date: date
    amount_minor: Amount
    cycle: date | None = None


class ConversionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: Literal[True]
    schedule: list[PaymentDate] = Field(min_length=1, max_length=121)

    @field_validator("confirmed", mode="before")
    @classmethod
    def require_explicit_confirmation(cls, value: object) -> Literal[True]:
        if value is not True:
            raise ValueError("Confirme explicitamente a conversão do cenário.")
        return True


class Line(BaseModel):
    source: Literal["commitment", "invoice", "recurring", "main_income", "purchase"]
    description: str
    direction: Literal["in", "out"]
    amount_minor: str | None
    original_date: date
    projected_date: date
    overdue: bool = False
    estimated: bool = False
    restricted: bool = False


class Balance(BaseModel):
    account_id: int
    name: str
    amount_minor: str | None
    restricted: bool


class Month(BaseModel):
    month: date
    inflows_minor: str
    outflows_minor: str
    base_balance_minor: str | None
    purchased_balance_minor: str | None
    purchase_outflow_minor: str
    difference_minor: str
    base_alert: Literal["negative", "below_threshold"] | None
    purchase_alert: Literal["negative", "below_threshold"] | None


class Comparison(BaseModel):
    scenario_name: str | None = None
    purchase: Purchase
    schedule: list[PaymentDate]
    remaining_after_horizon_minor: str
    lines: list[Line]
    convertible: bool


class Projection(BaseModel):
    reference_date: date
    end_date: date
    complete: bool
    opening_minor: str | None
    realized_inflows_minor: str
    realized_outflows_minor: str
    alert_threshold_minor: str
    balances: list[Balance]
    gaps: list[str]
    assumptions: list[str]
    lines: list[Line]
    months: list[Month]
    purchase: Comparison | None = None
    alternative: Comparison | None = None
    alternative_months: list[Month] | None = None
