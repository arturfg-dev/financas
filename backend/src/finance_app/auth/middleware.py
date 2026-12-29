"""Validate the browser origin before parsing request bodies or consulting cookies."""

from collections.abc import Awaitable, Callable

from fastapi import Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse, Response

from finance_app.auth.config import Policy
from finance_app.auth.passwords import HashBusy


def reject(status: int, detail: str) -> JSONResponse:
    return JSONResponse(
        {"detail": detail},
        status_code=status,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def safe_validation(request: Request, exc: Exception) -> Response:
    if not isinstance(exc, RequestValidationError) or request.url.path.startswith(
        ("/api/v1/auth", "/api/v1/admin")
    ):
        # FastAPI validation errors can echo both invalid field values and the whole body.
        return reject(422, "Dados de autenticação inválidos.")
    return await request_validation_exception_handler(request, exc)


def validate_request(request: Request) -> Response | None:
    policy: Policy = request.app.state.auth_policy
    internal_probe = (
        request.method == "GET"
        and request.url.path in {"/health", "/api/v1/health", "/api/v1/ready"}
        and request.client is not None
        and request.client.host == "127.0.0.1"
        and request.headers.getlist("host") == ["127.0.0.1:8000"]
    )
    if not internal_probe and not policy.accepts(request):
        return reject(400, "Host ou protocolo inválido.")
    if policy.origin and request.url.path.rstrip("/") in {
        "/docs",
        "/docs/oauth2-redirect",
        "/redoc",
        "/openapi.json",
    }:
        return reject(404, "Recurso indisponível.")
    origin = request.headers.getlist("origin")
    expected = f"{request.url.scheme}://{request.headers['host']}"
    unsafe = request.method not in {"GET", "HEAD", "OPTIONS"}
    if (unsafe or origin) and origin != [expected]:
        return reject(403, "Origem não autorizada.")
    if request.url.path.startswith("/api/v1/"):
        if unsafe and len(request.headers.getlist("content-type")) > 1:
            return reject(415, "Envie apenas um tipo de conteúdo.")
        if len(request.headers.getlist("sec-fetch-site")) > 1:
            return reject(403, "Origem não autorizada.")
        if request.headers.get("sec-fetch-site", "same-origin") not in {
            "same-origin",
            "none",
        }:
            return reject(403, "Origem não autorizada.")
    if request.url.path.startswith(("/api/v1/auth", "/api/v1/admin")):
        if request.query_params:
            pagination = {
                "/api/v1/admin/users": {"limit", "after"},
                "/api/v1/admin/invitations": {"limit", "offset"},
                "/api/v1/admin/audit-events": {"limit", "before"},
            }
            allowed = pagination.get(request.url.path, set())
            if request.method != "GET" or any(
                key not in allowed
                or not value.isascii()
                or not value.isdigit()
                or len(value) > 18
                or len(request.query_params.getlist(key)) != 1
                for key, value in request.query_params.multi_items()
            ):
                return reject(400, "Não envie parâmetros de autenticação na URL.")
        if unsafe:
            if len(request.headers.getlist("x-csrf-token")) != 1:
                return reject(403, "Confirmação de origem obrigatória.")
            if request.method == "POST" and request.url.path.rstrip("/").rsplit("/", 1)[
                -1
            ] in {
                "login",
                "reauthenticate",
                "change-password",
                "register",
                "reset-password",
                "validate-invitation",
                "invitations",
            }:
                if (
                    request.headers.get("content-type", "")
                    .split(";", 1)[0]
                    .strip()
                    .lower()
                    != "application/json"
                ):
                    return reject(415, "Envie JSON.")
                lengths = request.headers.getlist("content-length")
                if (
                    "transfer-encoding" in request.headers
                    or len(lengths) != 1
                    or not lengths[0].isascii()
                    or not lengths[0].isdigit()
                    or len(lengths[0]) > 5
                    or int(lengths[0]) > 8192
                ):
                    return reject(413, "Corpo ausente ou muito grande.")
    return None


async def security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    try:
        response = validate_request(request)
        if response is None:
            response = await call_next(request)
    except HashBusy:
        response = reject(429, "Muitas tentativas. Tente novamente mais tarde.")
        response.headers["Retry-After"] = "2"
    except SQLAlchemyError:
        response = reject(503, "Serviço temporariamente indisponível.")
    if request.app.state.auth_policy.origin and request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; connect-src 'self'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "font-src 'self'; form-action 'self'; frame-ancestors 'none'; "
        "base-uri 'none'; object-src 'none'"
    )
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["X-Frame-Options"] = "DENY"
    if response.status_code < 300 and hasattr(request.state, "session_view"):
        response.headers["X-Session-View"] = request.state.session_view
        response.headers["X-Session-Until"] = str(request.state.session_until)
    if not request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "no-store"
    return response
