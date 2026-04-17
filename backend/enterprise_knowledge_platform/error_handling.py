from __future__ import annotations

from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ApiErrorBody(BaseModel):
    code: str
    message: str
    trace_id: str


class ApiErrorEnvelope(BaseModel):
    error: ApiErrorBody


def _trace_id_from_request(request: Request) -> str:
    return getattr(request.state, "trace_id", "missing-trace-id")


def _error_response(*, status_code: int, code: str, message: str, trace_id: str) -> JSONResponse:
    payload = ApiErrorEnvelope(
        error=ApiErrorBody(code=code, message=message, trace_id=trace_id)
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error_response(
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
            code="validation_error",
            message=str(exc),
            trace_id=_trace_id_from_request(request),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return _error_response(
            status_code=exc.status_code,
            code="http_error",
            message=detail,
            trace_id=_trace_id_from_request(request),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, _: Exception) -> JSONResponse:
        return _error_response(
            status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
            code="internal_error",
            message="An unexpected platform error occurred.",
            trace_id=_trace_id_from_request(request),
        )
