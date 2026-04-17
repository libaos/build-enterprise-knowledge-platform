from fastapi import APIRouter, Request

from ...answer_contracts import (
    AnswerContract,
    AnswerPreviewRequest,
    StructuredAnswerResponse,
    build_answer_contract,
)
from ...answer_service import (
    RetrievalGenerationAnswerRequest,
    RetrievalOnlyAnswerRequest,
    RuleBasedAnswerComposer,
    build_retrieval_generation_answer,
    build_retrieval_only_answer,
)
from ...contracts import DomainCapability
from ...retrieval_index import RetrievalIndexStore
from ...retrieval_rerank import RetrievalReranker
from ...trace_store import TraceStore


def _retrieval_index(request: Request) -> RetrievalIndexStore:
    return request.app.state.retrieval_index


def _retrieval_reranker(request: Request) -> RetrievalReranker:
    return request.app.state.retrieval_reranker


def _answer_composer(request: Request) -> RuleBasedAnswerComposer:
    return request.app.state.answer_composer


def _trace_store(request: Request) -> TraceStore:
    return request.app.state.trace_store


def build_router() -> APIRouter:
    router = APIRouter(tags=["answer"])

    @router.get(
        "/capability",
        response_model=DomainCapability,
        summary="Answer capability placeholder",
    )
    async def get_capability() -> DomainCapability:
        return DomainCapability(
            domain="answer",
            summary="Unified answer capability entrypoint for structured retrieval-only and retrieval-generation responses.",
        )

    @router.get(
        "/contracts/response",
        response_model=AnswerContract,
        summary="Describe the structured answer envelope contract",
    )
    async def get_answer_contract() -> AnswerContract:
        return build_answer_contract()

    @router.post(
        "/preview",
        response_model=StructuredAnswerResponse,
        summary="Validate and serialize a structured answer envelope preview",
    )
    async def preview_answer(payload: AnswerPreviewRequest) -> StructuredAnswerResponse:
        return payload.to_response()

    @router.post(
        "/retrieval-only",
        response_model=StructuredAnswerResponse,
        summary="Return structured evidence results without synthesized answer text",
    )
    async def retrieval_only_answer(
        payload: RetrievalOnlyAnswerRequest,
        request: Request,
    ) -> StructuredAnswerResponse:
        return build_retrieval_only_answer(
            payload,
            retrieval_index=_retrieval_index(request),
            trace_store=_trace_store(request),
        )

    @router.post(
        "/retrieval-generation",
        response_model=StructuredAnswerResponse,
        summary="Generate an answer from retrieved evidence while preserving the shared answer envelope",
    )
    async def retrieval_generation_answer(
        payload: RetrievalGenerationAnswerRequest,
        request: Request,
    ) -> StructuredAnswerResponse:
        return build_retrieval_generation_answer(
            payload,
            retrieval_index=_retrieval_index(request),
            retrieval_reranker=_retrieval_reranker(request),
            answer_composer=_answer_composer(request),
            trace_store=_trace_store(request),
        )

    return router
