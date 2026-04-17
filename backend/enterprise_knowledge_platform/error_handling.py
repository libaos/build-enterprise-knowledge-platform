from __future__ import annotations

from http import HTTPStatus
from enum import StrEnum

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


class ErrorCode(StrEnum):
    AUTHENTICATION_ERROR = "authentication_error"
    DEPENDENCY_ERROR = "dependency_error"
    HTTP_ERROR = "http_error"
    INTERNAL_ERROR = "internal_error"
    UNSUPPORTED_SOURCE = "unsupported-source"
    VALIDATION_ERROR = "validation_error"


class PlatformError(Exception):
    code = ErrorCode.INTERNAL_ERROR
    status_code = HTTPStatus.INTERNAL_SERVER_ERROR

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AuthenticationFailure(PlatformError):
    code = ErrorCode.AUTHENTICATION_ERROR
    status_code = HTTPStatus.UNAUTHORIZED


class DependencyFailure(PlatformError):
    code = ErrorCode.DEPENDENCY_ERROR
    status_code = HTTPStatus.SERVICE_UNAVAILABLE


def _trace_id_from_request(request: Request) -> str:
    return getattr(request.state, "trace_id", "missing-trace-id")


def _error_response(*, status_code: int, code: str, message: str, trace_id: str) -> JSONResponse:
    payload = ApiErrorEnvelope(
        error=ApiErrorBody(code=code, message=message, trace_id=trace_id)
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(PlatformError)
    async def handle_platform_error(request: Request, exc: PlatformError) -> JSONResponse:
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            trace_id=_trace_id_from_request(request),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        error_code = ErrorCode.VALIDATION_ERROR
        message = str(exc)
        if len(errors) == 1 and errors[0].get("type") == "unsupported_source":
            error_code = ErrorCode.UNSUPPORTED_SOURCE
            message = errors[0]["msg"]
        return _error_response(
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
            code=error_code,
            message=message,
            trace_id=_trace_id_from_request(request),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        code = ErrorCode.HTTP_ERROR
        if exc.status_code in {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN}:
            code = ErrorCode.AUTHENTICATION_ERROR
        return _error_response(
            status_code=exc.status_code,
            code=code,
            message=detail,
            trace_id=_trace_id_from_request(request),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, _: Exception) -> JSONResponse:
        return _error_response(
            status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
            code=ErrorCode.INTERNAL_ERROR,
            message="An unexpected platform error occurred.",
            trace_id=_trace_id_from_request(request),
        )
