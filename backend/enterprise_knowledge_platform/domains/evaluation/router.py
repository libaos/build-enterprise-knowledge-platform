from fastapi import APIRouter, HTTPException, Request, status

from ...contracts import DomainCapability
from ...answer_service import RuleBasedAnswerComposer
from ...evaluation_bad_case_service import (
    BadCaseReplayCollection,
    BadCaseReplayRequest,
    BadCaseReplayResponse,
    create_bad_case,
    list_bad_case_replays,
    replay_bad_case,
)
from ...evaluation_bucket_analysis import (
    EvaluationBucketAnalysisResponse,
    EvaluationBucketDimension,
    EvaluationBucketFilters,
    analyze_buckets,
)
from ...evaluation_executor import (
    EvaluationExecutionRequest,
    EvaluationExecutionResponse,
    execute_evaluation_run,
)
from ...evaluation_failure_attribution import BadCaseAttributionReport, attribute_bad_case
from ...evaluation_models import BadCaseRecord, BadCaseRegistration
from ...evaluation_store import BadCaseNotFoundError, EvaluationRunNotFoundError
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
        "/bad-cases",
        response_model=BadCaseRecord,
        status_code=status.HTTP_201_CREATED,
        summary="Persist a bad case with enough replay context for later regression checks",
    )
    async def create_bad_case_record(payload: BadCaseRegistration, request: Request) -> BadCaseRecord:
        return create_bad_case(
            payload,
            evaluation_store=_evaluation_store(request),
        )

    @router.get(
        "/bad-cases/{bad_case_id}/replays",
        response_model=BadCaseReplayCollection,
        summary="List persisted replay history for one bad case",
    )
    async def get_bad_case_replays(
        bad_case_id: str,
        request: Request,
    ) -> BadCaseReplayCollection:
        try:
            return list_bad_case_replays(
                bad_case_id,
                evaluation_store=_evaluation_store(request),
            )
        except BadCaseNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.get(
        "/bad-cases/{bad_case_id}/attribution",
        response_model=BadCaseAttributionReport,
        summary="Explain whether a persisted bad case came from retrieval, generation, or both",
    )
    async def get_bad_case_attribution(
        bad_case_id: str,
        request: Request,
    ) -> BadCaseAttributionReport:
        try:
            bad_case = _evaluation_store(request).get_bad_case(bad_case_id)
        except BadCaseNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        return attribute_bad_case(bad_case)

    @router.get(
        "/analysis/buckets",
        response_model=EvaluationBucketAnalysisResponse,
        summary="Filter and aggregate evaluation case results by department, document type, or question type",
    )
    async def get_bucket_analysis(
        run_id: str,
        group_by: EvaluationBucketDimension,
        request: Request,
        department: str | None = None,
        document_type: str | None = None,
        question_type: str | None = None,
    ) -> EvaluationBucketAnalysisResponse:
        try:
            return analyze_buckets(
                run_id=run_id,
                group_by=group_by,
                filters=EvaluationBucketFilters(
                    department=department,
                    document_type=document_type,
                    question_type=question_type,
                ),
                evaluation_store=_evaluation_store(request),
            )
        except EvaluationRunNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.post(
        "/bad-cases/{bad_case_id}/replays",
        response_model=BadCaseReplayResponse,
        status_code=status.HTTP_201_CREATED,
        summary="Replay a persisted bad case and compare the new result against the original failure",
    )
    async def replay_bad_case_record(
        bad_case_id: str,
        payload: BadCaseReplayRequest,
        request: Request,
    ) -> BadCaseReplayResponse:
        try:
            return replay_bad_case(
                bad_case_id,
                payload,
                evaluation_store=_evaluation_store(request),
                retrieval_index=_retrieval_index(request),
                retrieval_reranker=_retrieval_reranker(request),
                answer_composer=_answer_composer(request),
                trace_store=_trace_store(request),
            )
        except BadCaseNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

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
