from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Iterator
from uuid import uuid4

from fastapi import BackgroundTasks
from fastapi import FastAPI, Request, Response
from pydantic import BaseModel


TRACE_HEADER = "X-Trace-Id"
TRACE_ID_CONTEXT: ContextVar[str | None] = ContextVar("enterprise_knowledge_trace_id", default=None)


class TraceContext(BaseModel):
    trace_id: str

    def as_headers(self) -> dict[str, str]:
        return {TRACE_HEADER: self.trace_id}

    @classmethod
    def from_request(cls, request: Request) -> "TraceContext":
        return cls(trace_id=_trace_id_from_request(request))

    @classmethod
    def from_current(cls) -> "TraceContext":
        trace_id = current_trace_id()
        if trace_id is None:
            raise RuntimeError("No trace identifier is bound to the current context.")
        return cls(trace_id=trace_id)


def _trace_id_from_request(request: Request) -> str:
    return getattr(request.state, "trace_id")


def current_trace_id() -> str | None:
    return TRACE_ID_CONTEXT.get()


@contextmanager
def bind_trace_context(trace_id: str) -> Iterator[TraceContext]:
    token: Token[str | None] = TRACE_ID_CONTEXT.set(trace_id)
    try:
        yield TraceContext(trace_id=trace_id)
    finally:
        TRACE_ID_CONTEXT.reset(token)


def add_trace_bound_task(
    background_tasks: BackgroundTasks,
    trace_context: TraceContext,
    task,
    *args,
    **kwargs,
) -> None:
    def _runner() -> None:
        with bind_trace_context(trace_context.trace_id):
            task(*args, **kwargs)

    background_tasks.add_task(_runner)


def register_trace_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def add_trace_id(request: Request, call_next) -> Response:
        trace_id = request.headers.get(TRACE_HEADER) or uuid4().hex
        request.state.trace_id = trace_id
        token = TRACE_ID_CONTEXT.set(trace_id)
        try:
            response = await call_next(request)
        finally:
            TRACE_ID_CONTEXT.reset(token)
        response.headers[TRACE_HEADER] = trace_id
        return response
