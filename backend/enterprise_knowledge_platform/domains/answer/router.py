from fastapi import APIRouter

from ...answer_contracts import (
    AnswerContract,
    AnswerPreviewRequest,
    StructuredAnswerResponse,
    build_answer_contract,
)
from ...contracts import DomainCapability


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

    return router
