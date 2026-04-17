from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI, Request, Response


TRACE_HEADER = "X-Trace-Id"


def register_trace_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def add_trace_id(request: Request, call_next) -> Response:
        trace_id = request.headers.get(TRACE_HEADER) or uuid4().hex
        request.state.trace_id = trace_id
        response = await call_next(request)
        response.headers[TRACE_HEADER] = trace_id
        return response
