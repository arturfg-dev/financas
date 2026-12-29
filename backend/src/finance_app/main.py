from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

from finance_app.accounts import router as accounts_router
from finance_app.auth.config import load_policy
from finance_app.auth.management import router as management_router
from finance_app.auth.middleware import safe_validation, security_headers
from finance_app.auth.routes import router as auth_router
from finance_app.categories import router as categories_router
from finance_app.credit.routes import router as credit_router
from finance_app.dashboard import router as dashboard_router
from finance_app.financial import financial_session
from finance_app.planning.routes import router as planning_router
from finance_app.portability.routes import diagnostics
from finance_app.portability.routes import router as portability_router
from finance_app.recurrence import router as recurring_router
from finance_app.settings import router as settings_router
from finance_app.transactions import router as transactions_router

policy = load_policy()
app = FastAPI(
    title="Finanças",
    openapi_url=None if policy.origin else "/openapi.json",
)
app.state.auth_policy = policy
app.add_exception_handler(RequestValidationError, safe_validation)
app.middleware("http")(security_headers)
app.include_router(auth_router)
app.include_router(management_router)


for router in (
    settings_router,
    categories_router,
    accounts_router,
    transactions_router,
    dashboard_router,
    credit_router,
    recurring_router,
    planning_router,
    portability_router,
):
    app.include_router(router, dependencies=[Depends(financial_session)])


app.include_router(diagnostics)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


@app.get("/health", response_model=HealthResponse)
@app.get("/api/v1/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse()


static_dir = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if static_dir.is_dir():

    @app.get("/conta", include_in_schema=False)
    @app.get("/administracao", include_in_schema=False)
    @app.get("/configuracoes", include_in_schema=False)
    @app.get("/cartoes", include_in_schema=False)
    @app.get("/planejamento", include_in_schema=False)
    @app.get("/recorrencias", include_in_schema=False)
    @app.get("/transacoes", include_in_schema=False)
    def settings_page() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
