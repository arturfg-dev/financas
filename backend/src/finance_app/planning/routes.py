from typing import Annotated, cast

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from finance_app.accounts import today
from finance_app.financial import SessionDep
from finance_app.ownership import find_owned, owner_id
from finance_app.planning.conversion import commit_purchase
from finance_app.planning.models import Scenario
from finance_app.planning.projection import (
    payment_schedule,
    project,
    scenario_purchase,
)
from finance_app.planning.schemas import (
    ConversionInput,
    Horizon,
    Projection,
    RenameInput,
    ScenarioInput,
    ScenarioOutput,
    SimulationInput,
)

router = APIRouter(prefix="/api/v1/planning", tags=["planning"])


def find_scenario(session: Session, scenario_id: int) -> Scenario:
    scenario = find_owned(session, Scenario, scenario_id)
    if scenario is None:
        raise HTTPException(404, "Cenário não encontrado.")
    return scenario


def find_open_scenario(session: Session, scenario_id: int | None) -> Scenario | None:
    if scenario_id is None:
        return None
    scenario = find_scenario(session, scenario_id)
    if scenario.converted_date is not None:
        raise HTTPException(
            409,
            "A compra deste cenário já foi lançada e pode integrar o cenário atual.",
        )
    return scenario


@router.get("/projection", response_model=Projection)
def base_projection(
    session: SessionDep,
    horizon_months: int = 3,
    alert_threshold_minor: Annotated[int, Query(ge=0, le=9_007_199_254_740_991)] = 0,
) -> Projection:
    if horizon_months not in (3, 6, 12):
        raise HTTPException(422, "Escolha um horizonte de 3, 6 ou 12 meses.")
    return project(
        session, today(), cast(Horizon, horizon_months), alert_threshold_minor
    )


@router.post("/simulate", response_model=Projection)
def simulate(payload: SimulationInput, session: SessionDep) -> Projection:
    alternate = find_open_scenario(session, payload.comparison_id)
    return project(
        session,
        today(),
        payload.horizon_months,
        payload.alert_threshold_minor,
        payload.purchase,
        alternate,
    )


@router.get("/scenarios", response_model=list[ScenarioOutput])
def list_scenarios(session: SessionDep) -> list[Scenario]:
    return list(
        session.scalars(
            select(Scenario)
            .where(Scenario.user_id == owner_id(session))
            .order_by(Scenario.id.desc())
        )
    )


@router.post("/scenarios", response_model=ScenarioOutput, status_code=201)
def save_scenario(payload: ScenarioInput, session: SessionDep) -> Scenario:
    payment_schedule(session, payload)
    scenario = Scenario(**payload.model_dump())
    session.add(scenario)
    session.commit()
    return scenario


@router.put("/scenarios/{scenario_id}", response_model=ScenarioOutput)
def rename_scenario(
    scenario_id: int, payload: RenameInput, session: SessionDep
) -> Scenario:
    scenario = find_scenario(session, scenario_id)
    scenario.name = payload.name
    session.commit()
    return scenario


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete_scenario(scenario_id: int, session: SessionDep) -> Response:
    session.delete(find_scenario(session, scenario_id))
    session.commit()
    return Response(status_code=204)


@router.get("/scenarios/{scenario_id}/projection", response_model=Projection)
def saved_projection(
    scenario_id: int, session: SessionDep, comparison_id: int | None = None
) -> Projection:
    scenario = find_open_scenario(session, scenario_id)
    assert scenario is not None
    alternate = find_open_scenario(session, comparison_id)
    return project(
        session,
        today(),
        cast(Horizon, scenario.horizon_months),
        scenario.alert_threshold_minor,
        scenario_purchase(scenario),
        alternate,
    )


@router.post("/scenarios/{scenario_id}/convert", response_model=ScenarioOutput)
def convert_scenario(
    scenario_id: int, payload: ConversionInput, session: SessionDep
) -> Scenario:
    scenario = find_scenario(session, scenario_id)
    commit_purchase(session, scenario, today(), payload.schedule)
    session.commit()
    return scenario
