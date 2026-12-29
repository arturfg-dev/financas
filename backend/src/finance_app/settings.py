from calendar import monthrange
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Integer,
    String,
    UniqueConstraint,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column

from finance_app.financial import SessionDep
from finance_app.ownership import Base, Owned, owner_id


class Settings(Owned, Base):
    __tablename__ = "user_settings"
    __table_args__ = (
        UniqueConstraint("user_id"),
        CheckConstraint("main_income_day IS NULL OR main_income_day BETWEEN 1 AND 31"),
        CheckConstraint(
            "main_income_amount_minor IS NULL OR main_income_amount_minor >= 0"
        ),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    onboarding: Mapped[str] = mapped_column(String, default="new")
    locale: Mapped[str] = mapped_column(String, default="pt-BR")
    currency: Mapped[str] = mapped_column(String, default="BRL")
    timezone: Mapped[str] = mapped_column(String, default="America/Sao_Paulo")
    income_day_mode: Mapped[str] = mapped_column(String, default="unset")
    main_income_day: Mapped[int | None] = mapped_column(Integer)
    main_income_amount_minor: Mapped[int | None] = mapped_column(Integer)
    main_income_name: Mapped[str | None] = mapped_column(String(100))
    main_income_variable: Mapped[bool] = mapped_column(Boolean, default=False)


class SettingsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    onboarding: Literal["new", "skipped", "completed"]
    locale: Literal["pt-BR"]
    currency: Literal["BRL"]
    timezone: Literal["America/Sao_Paulo"]
    income_day_mode: Literal["unset", "fixed", "irregular"]
    main_income_day: int | None = Field(ge=1, le=31)
    main_income_amount_minor: int | None = Field(ge=0, le=9_007_199_254_740_991)
    main_income_name: str | None = Field(max_length=100)
    main_income_variable: bool

    @model_validator(mode="after")
    def validate_day(self) -> "SettingsInput":
        if (self.income_day_mode == "fixed") != (self.main_income_day is not None):
            raise ValueError(
                "Informe um dia de 1 a 31 apenas para recebimento em dia fixo."
            )
        return self


class SettingsOutput(SettingsInput):
    model_config = ConfigDict(from_attributes=True)


def day_in_month(year: int, month: int, day: int) -> date:
    if not 1 <= day <= 31:
        raise ValueError("Dia deve estar entre 1 e 31")
    return date(year, month, min(day, monthrange(year, month)[1]))


router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


@router.get("", response_model=SettingsOutput)
def read_settings(session: SessionDep) -> Settings:
    settings = session.scalar(
        select(Settings).where(Settings.user_id == owner_id(session))
    )
    if settings is None:
        raise HTTPException(
            status_code=503, detail="Configurações indisponíveis; execute as migrações."
        )
    return settings


@router.put("", response_model=SettingsOutput)
def save_settings(payload: SettingsInput, session: SessionDep) -> Settings:
    settings = read_settings(session)
    for key, value in payload.model_dump().items():
        setattr(settings, key, value)
    session.commit()
    session.refresh(settings)
    return settings
