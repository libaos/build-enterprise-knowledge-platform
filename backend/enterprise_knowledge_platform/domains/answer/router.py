from fastapi import APIRouter, Request

from ...answer_contracts import (
    AnswerContract,
    AnswerPreviewRequest,
    StructuredAnswerResponse,
    build_answer_contract,
)
from ...answer_service import RetrievalOnlyAnswerRequest, build_retrieval_only_answer
from ...contracts import DomainCapability
from ...retrieval_index import RetrievalIndexStore


def _retrieval_index(request: Request) -> RetrievalIndexStore:
    return request.app.state.retrieval_index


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
        )

    return router
