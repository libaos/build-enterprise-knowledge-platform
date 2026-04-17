from fastapi import APIRouter, Request, status

from ...contracts import DomainCapability
from ...answer_service import RuleBasedAnswerComposer
from ...evaluation_executor import (
    EvaluationExecutionRequest,
    EvaluationExecutionResponse,
    execute_evaluation_run,
)
from ...evaluation_store import EvaluationStore
from ...phase_one_acceptance import (
    PhaseOneAcceptanceContract,
    build_phase_one_acceptance_contract,
)
from ...phase_one_seed_data import PhaseOneSeedBundle, build_phase_one_seed_bundle
from ...retrieval_index import RetrievalIndexStore
from ...retrieval_rerank import RetrievalReranker
from ...trace_store import TraceStore


def _evaluation_store(request: Request) -> EvaluationStore:
    return request.app.state.evaluation_store


def _retrieval_index(request: Request) -> RetrievalIndexStore:
    return request.app.state.retrieval_index


def _retrieval_reranker(request: Request) -> RetrievalReranker:
    return request.app.state.retrieval_reranker


def _answer_composer(request: Request) -> RuleBasedAnswerComposer:
    return request.app.state.answer_composer


def _trace_store(request: Request) -> TraceStore:
    return request.app.state.trace_store


def build_router():
    router = APIRouter(tags=["evaluation"])

    @router.get(
        "/capability",
        response_model=DomainCapability,
        summary="Evaluation capability placeholder",
    )
    async def get_capability() -> DomainCapability:
        return DomainCapability(
            domain="evaluation",
            summary="Unified evaluation capability entrypoint for quality history, bad-case workflows, and acceptance gating.",
        )

    @router.get(
        "/acceptance/phase-one",
        response_model=PhaseOneAcceptanceContract,
        summary="Describe the versioned phase-one acceptance contract",
    )
    async def get_phase_one_acceptance_contract() -> PhaseOneAcceptanceContract:
        return build_phase_one_acceptance_contract()

    @router.get(
        "/seeds/phase-one",
        response_model=PhaseOneSeedBundle,
        summary="Describe the phase-one representative seed corpus and question set",
    )
    async def get_phase_one_seed_bundle() -> PhaseOneSeedBundle:
        return build_phase_one_seed_bundle()

    @router.post(
        "/runs/execute",
        response_model=EvaluationExecutionResponse,
        status_code=status.HTTP_201_CREATED,
        summary="Execute a persisted evaluation dataset and record core quality metrics",
    )
    async def execute_run(
        payload: EvaluationExecutionRequest,
        request: Request,
    ) -> EvaluationExecutionResponse:
        return execute_evaluation_run(
            payload,
            evaluation_store=_evaluation_store(request),
            retrieval_index=_retrieval_index(request),
            retrieval_reranker=_retrieval_reranker(request),
            answer_composer=_answer_composer(request),
            trace_store=_trace_store(request),
        )

    return router
