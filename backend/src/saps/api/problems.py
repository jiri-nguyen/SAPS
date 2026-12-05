"""RFC 9457 problem details for every error response (OpenAPI `Problem`)."""

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from saps.ports.erp import ErpUnavailableError

PROBLEM_JSON = "application/problem+json"
ERP_UNAVAILABLE = "The ERP cannot be reached. Try again in a few minutes."
log = logging.getLogger("saps.api")


def problem(
    status: int, detail: str | None = None, errors: list[dict[str, str]] | None = None
) -> JSONResponse:
    body: dict[str, Any] = {"type": "about:blank", "title": HTTPStatus(status).phrase, "status": status}
    if detail:
        body["detail"] = detail
    if errors:
        body["errors"] = errors
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON)


class FieldProblem(StarletteHTTPException):
    """An error answer that names the fields at fault (`errors` of the Problem schema)."""

    def __init__(self, status_code: int, detail: str, errors: list[dict[str, str]]) -> None:
        super().__init__(status_code, detail)
        self.errors = errors


async def _http_exception(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    errors = exc.errors if isinstance(exc, FieldProblem) else None
    response = problem(exc.status_code, str(exc.detail) if exc.detail else None, errors)
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [
        {"field": ".".join(str(part) for part in err["loc"][1:]), "message": str(err["msg"])}
        for err in exc.errors()
    ]
    return problem(HTTPStatus.BAD_REQUEST, "The request is not valid.", errors)


async def _erp_unavailable(request: Request, exc: Exception) -> JSONResponse:
    """SAPS-48 BR-06: the ERP Data Port failed; the transaction was rolled back, nothing is saved."""
    log.warning("erp_unavailable_answered", extra={"path": request.url.path, "error": str(exc)})
    return problem(HTTPStatus.SERVICE_UNAVAILABLE, ERP_UNAVAILABLE)


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Any other error: 500 problem+json without internal details; the details go to the log."""
    log.error("unhandled_error", exc_info=exc, extra={"path": request.url.path, "method": request.method})
    return problem(HTTPStatus.INTERNAL_SERVER_ERROR, "An unexpected error occurred. Please try again.")


def install_problem_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_exception)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(ErpUnavailableError, _erp_unavailable)
    app.add_exception_handler(Exception, _unexpected_error)
