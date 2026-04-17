from __future__ import annotations

from math import log2
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .answer_service import (
    RetrievalGenerationAnswerRequest,
    RuleBasedAnswerComposer,
    build_retrieval_generation_answer,
)
from .document_models import DocumentReference
from .evaluation_bad_case_service import create_bad_case
from .evaluation_models import (
    EVALUATION_DATASET_CASE_ID_PATTERN,
    EVALUATION_DATASET_ID_PATTERN,
    BadCaseRecord,
    BadCaseRegistration,
    EvaluationCaseResultInput,
    EvaluationMetricCategory,
    EvaluationMetricResultInput,
    EvaluationMetricResultRecord,
    EvaluationRunRecord,
    EvaluationRunRegistration,
    EvaluationRunStatus,
)
from .evaluation_store import EvaluationStore
from .retrieval_contracts import RetrievalUnitLevel
from .retrieval_index import RetrievalIndexStore, RetrievalRecallRequest
from .retrieval_rerank import RetrievalReranker
from .trace_store import TraceStore


class EvaluationExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(pattern=EVALUATION_DATASET_ID_PATTERN)
    initiated_by: str = Field(min_length=1)
    trigger: str = Field(min_length=1)
    git_commit: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    enabled_unit_levels: list[RetrievalUnitLevel] = Field(
        default_factory=lambda: list(RetrievalUnitLevel)
    )
    rerank_provider: str = Field(default="rule_based", min_length=1)
    allow_rerank_fallback: bool = True
    allow_generation_fallback: bool = True
    persist_bad_cases: bool = False
    retrieval_config_fingerprint: str | None = None
    rerank_config_fingerprint: str | None = None
    answer_config_fingerprint: str | None = None

    @field_validator("enabled_unit_levels")
    @classmethod
    def require_unique_levels(
        cls,
        enabled_unit_levels: list[RetrievalUnitLevel],
    ) -> list[RetrievalUnitLevel]:
        unique_levels = list(dict.fromkeys(enabled_unit_levels))
        if not unique_levels:
            raise ValueError("Evaluation execution must enable at least one retrieval unit level.")
        return unique_levels


class EvaluationRetrievalCaseResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_case_id: str = Field(pattern=EVALUATION_DATASET_CASE_ID_PATTERN)
    trace_id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    expected_document_refs: list[DocumentReference] = Field(default_factory=list)
    retrieved_document_refs: list[DocumentReference] = Field(default_factory=list)
    first_relevant_rank: int | None = Field(default=None, ge=1)
    recall_at_k: float = 0.0
    mrr: float = 0.0
    ndcg_at_k: float = 0.0
    hit_rate: float = 0.0


class EvaluationAnswerCaseResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_case_id: str = Field(pattern=EVALUATION_DATASET_CASE_ID_PATTERN)
    trace_id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    question_type: str = Field(min_length=1)
    answer_supported: bool
    refusal_expected: bool
    refusal_observed: bool
    citation_correct: bool
    citation_document_refs: list[DocumentReference] = Field(default_factory=list)
    answer_summary: str = Field(min_length=1)
    execution_error: str | None = None


class EvaluationAnswerResultSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_cases: int = Field(ge=0)
    supported_count: int = Field(ge=0)
    refused_count: int = Field(ge=0)
    citation_correct_count: int = Field(ge=0)
    execution_error_count: int = Field(ge=0)
    summary: str = Field(min_length=1)


class EvaluationExecutionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run: EvaluationRunRecord
    metric_results: list[EvaluationMetricResultRecord] = Field(default_factory=list)
    retrieval_case_results: list[EvaluationRetrievalCaseResult] = Field(default_factory=list)
    answer_case_results: list[EvaluationAnswerCaseResult] = Field(default_factory=list)
    answer_result_summary: EvaluationAnswerResultSummary
    persisted_bad_cases: list[BadCaseRecord] = Field(default_factory=list)


def execute_evaluation_run(
    payload: EvaluationExecutionRequest,
    *,
    evaluation_store: EvaluationStore,
    retrieval_index: RetrievalIndexStore,
    retrieval_reranker: RetrievalReranker,
    answer_composer: RuleBasedAnswerComposer,
    trace_store: TraceStore | None = None,
) -> EvaluationExecutionResponse:
    dataset = evaluation_store.get_dataset(payload.dataset_id)
    dataset_cases = evaluation_store.list_dataset_cases(dataset_id=payload.dataset_id)

    retrieval_case_results = [
        _run_retrieval_case(
            dataset_case=dataset_case,
            dataset_id=payload.dataset_id,
            top_k=payload.top_k,
            enabled_unit_levels=payload.enabled_unit_levels,
            retrieval_index=retrieval_index,
            environment=dataset.environment,
        )
        for dataset_case in dataset_cases
        if dataset_case.expected_document_refs
    ]

    answer_case_results: list[EvaluationAnswerCaseResult] = []
    run_status = EvaluationRunStatus.COMPLETED
    for dataset_case in dataset_cases:
        if dataset_case.evaluation_mode != "retrieval_generation":
            continue
        answer_case_result = _run_answer_case(
            dataset_case=dataset_case,
            dataset_id=payload.dataset_id,
            payload=payload,
            retrieval_index=retrieval_index,
            retrieval_reranker=retrieval_reranker,
            answer_composer=answer_composer,
            environment=dataset.environment,
            trace_store=trace_store,
        )
        if answer_case_result.execution_error is not None:
            run_status = EvaluationRunStatus.FAILED
        answer_case_results.append(answer_case_result)

    run = evaluation_store.create_run(
        EvaluationRunRegistration(
            dataset_id=dataset.dataset_id,
            environment=dataset.environment,
            initiated_by=payload.initiated_by,
            trigger=payload.trigger,
            status=run_status,
            git_commit=payload.git_commit,
            retrieval_config_fingerprint=(
                payload.retrieval_config_fingerprint
                or _default_retrieval_fingerprint(payload)
            ),
            rerank_config_fingerprint=(
                payload.rerank_config_fingerprint
                or payload.rerank_provider
            ),
            answer_config_fingerprint=(
                payload.answer_config_fingerprint
                or _default_answer_fingerprint(payload)
            ),
            case_count=len(dataset_cases),
        )
    )
    answer_result_summary = _build_answer_result_summary(answer_case_results)
    metric_inputs = _build_metric_inputs(
        retrieval_case_results=retrieval_case_results,
        answer_case_results=answer_case_results,
        answer_result_summary=answer_result_summary,
        top_k=payload.top_k,
    )
    metric_results = [
        evaluation_store.record_metric_result(run_id=run.run_id, payload=metric_input)
        for metric_input in metric_inputs
    ]
    _record_case_results(
        dataset_cases=dataset_cases,
        retrieval_case_results=retrieval_case_results,
        answer_case_results=answer_case_results,
        run=run,
        evaluation_store=evaluation_store,
    )
    persisted_bad_cases = _persist_bad_cases(
        payload=payload,
        dataset_cases=dataset_cases,
        run=run,
        answer_case_results=answer_case_results,
        evaluation_store=evaluation_store,
    )

    return EvaluationExecutionResponse(
        run=run,
        metric_results=metric_results,
        retrieval_case_results=retrieval_case_results,
        answer_case_results=answer_case_results,
        answer_result_summary=answer_result_summary,
        persisted_bad_cases=persisted_bad_cases,
    )


def _run_retrieval_case(
    *,
    dataset_case,
    dataset_id: str,
    top_k: int,
    enabled_unit_levels: list[RetrievalUnitLevel],
    retrieval_index: RetrievalIndexStore,
    environment,
) -> EvaluationRetrievalCaseResult:
    trace_id = _build_trace_id(
        dataset_id=dataset_id,
        dataset_case_id=dataset_case.dataset_case_id,
        suffix="retrieval",
    )
    recalled_candidates = retrieval_index.recall(
        RetrievalRecallRequest(
            trace_id=trace_id,
            query=dataset_case.question,
            environment=environment,
            enabled_unit_levels=enabled_unit_levels,
            top_k=top_k,
        )
    ).candidates

    expected_refs = _unique_references(dataset_case.expected_document_refs)
    retrieved_refs = _candidate_references(recalled_candidates)
    expected_keys = {_reference_key(reference) for reference in expected_refs}
    relevant_ranks = [
        index
        for index, reference in enumerate(retrieved_refs, start=1)
        if _reference_key(reference) in expected_keys
    ]
    relevant_hits = len(relevant_ranks)

    recall_at_k = 0.0 if not expected_refs else relevant_hits / len(expected_refs)
    first_relevant_rank = relevant_ranks[0] if relevant_ranks else None
    mrr = 0.0 if first_relevant_rank is None else 1 / first_relevant_rank
    ndcg_at_k = _ndcg_at_k(
        ranked_refs=retrieved_refs,
        expected_refs=expected_refs,
        top_k=top_k,
    )
    hit_rate = 1.0 if relevant_hits else 0.0

    return EvaluationRetrievalCaseResult(
        dataset_case_id=dataset_case.dataset_case_id,
        trace_id=trace_id,
        question=dataset_case.question,
        expected_document_refs=expected_refs,
        retrieved_document_refs=retrieved_refs,
        first_relevant_rank=first_relevant_rank,
        recall_at_k=round(recall_at_k, 6),
        mrr=round(mrr, 6),
        ndcg_at_k=round(ndcg_at_k, 6),
        hit_rate=hit_rate,
    )


def _run_answer_case(
    *,
    dataset_case,
    dataset_id: str,
    payload: EvaluationExecutionRequest,
    retrieval_index: RetrievalIndexStore,
    retrieval_reranker: RetrievalReranker,
    answer_composer: RuleBasedAnswerComposer,
    environment,
    trace_store: TraceStore | None,
) -> EvaluationAnswerCaseResult:
    trace_id = _build_trace_id(
        dataset_id=dataset_id,
        dataset_case_id=dataset_case.dataset_case_id,
        suffix="answer",
    )
    refusal_expected = dataset_case.question_type.lower() == "refusal"

    try:
        response = build_retrieval_generation_answer(
            RetrievalGenerationAnswerRequest(
                trace_id=trace_id,
                query=dataset_case.question,
                environment=environment,
                enabled_unit_levels=payload.enabled_unit_levels,
                top_k=payload.top_k,
                rerank_provider=payload.rerank_provider,
                allow_rerank_fallback=payload.allow_rerank_fallback,
                allow_generation_fallback=payload.allow_generation_fallback,
            ),
            retrieval_index=retrieval_index,
            retrieval_reranker=retrieval_reranker,
            answer_composer=answer_composer,
            trace_store=trace_store,
        )
        citation_document_refs = _citation_references(response.citations)
        refusal_observed = not response.answer_supported
        citation_correct = _is_citation_correct(
            expected_refs=dataset_case.expected_document_refs,
            actual_refs=citation_document_refs,
            refusal_expected=refusal_expected,
            refusal_observed=refusal_observed,
        )
        return EvaluationAnswerCaseResult(
            dataset_case_id=dataset_case.dataset_case_id,
            trace_id=trace_id,
            question=dataset_case.question,
            question_type=dataset_case.question_type,
            answer_supported=response.answer_supported,
            refusal_expected=refusal_expected,
            refusal_observed=refusal_observed,
            citation_correct=citation_correct,
            citation_document_refs=citation_document_refs,
            answer_summary=response.answer_text or response.refusal_reason or "No answer output.",
            execution_error=None,
        )
    except Exception as exc:
        return EvaluationAnswerCaseResult(
            dataset_case_id=dataset_case.dataset_case_id,
            trace_id=trace_id,
            question=dataset_case.question,
            question_type=dataset_case.question_type,
            answer_supported=False,
            refusal_expected=refusal_expected,
            refusal_observed=False,
            citation_correct=False,
            citation_document_refs=[],
            answer_summary="Evaluation execution failed before an answer summary was produced.",
            execution_error=str(exc),
        )


def _build_metric_inputs(
    *,
    retrieval_case_results: list[EvaluationRetrievalCaseResult],
    answer_case_results: list[EvaluationAnswerCaseResult],
    answer_result_summary: EvaluationAnswerResultSummary,
    top_k: int,
) -> list[EvaluationMetricResultInput]:
    retrieval_sample_size = len(retrieval_case_results)
    retrieval_summary = (
        f"Computed retrieval metrics across {retrieval_sample_size} case(s) at top_k={top_k}."
    )
    answer_sample_size = len(answer_case_results)
    return [
        EvaluationMetricResultInput(
            metric_name=f"recall_at_{top_k}",
            metric_category=EvaluationMetricCategory.RETRIEVAL,
            metric_value=round(_average(result.recall_at_k for result in retrieval_case_results), 6),
            sample_size=retrieval_sample_size,
            summary=retrieval_summary,
        ),
        EvaluationMetricResultInput(
            metric_name="mrr",
            metric_category=EvaluationMetricCategory.RETRIEVAL,
            metric_value=round(_average(result.mrr for result in retrieval_case_results), 6),
            sample_size=retrieval_sample_size,
            summary=retrieval_summary,
        ),
        EvaluationMetricResultInput(
            metric_name=f"ndcg_at_{top_k}",
            metric_category=EvaluationMetricCategory.RETRIEVAL,
            metric_value=round(_average(result.ndcg_at_k for result in retrieval_case_results), 6),
            sample_size=retrieval_sample_size,
            summary=retrieval_summary,
        ),
        EvaluationMetricResultInput(
            metric_name=f"hit_rate_at_{top_k}",
            metric_category=EvaluationMetricCategory.RETRIEVAL,
            metric_value=round(_average(result.hit_rate for result in retrieval_case_results), 6),
            sample_size=retrieval_sample_size,
            summary=retrieval_summary,
        ),
        EvaluationMetricResultInput(
            metric_name="refusal_rate",
            metric_category=EvaluationMetricCategory.ANSWER,
            metric_value=round(
                _average(1.0 if result.refusal_observed else 0.0 for result in answer_case_results),
                6,
            ),
            sample_size=answer_sample_size,
            summary=answer_result_summary.summary,
        ),
        EvaluationMetricResultInput(
            metric_name="citation_correctness",
            metric_category=EvaluationMetricCategory.ANSWER,
            metric_value=round(
                _average(1.0 if result.citation_correct else 0.0 for result in answer_case_results),
                6,
            ),
            sample_size=answer_sample_size,
            summary=answer_result_summary.summary,
        ),
    ]


def _build_answer_result_summary(
    answer_case_results: list[EvaluationAnswerCaseResult],
) -> EvaluationAnswerResultSummary:
    total_cases = len(answer_case_results)
    supported_count = sum(1 for result in answer_case_results if result.answer_supported)
    refused_count = sum(1 for result in answer_case_results if result.refusal_observed)
    citation_correct_count = sum(1 for result in answer_case_results if result.citation_correct)
    execution_error_count = sum(1 for result in answer_case_results if result.execution_error is not None)
    if total_cases == 0:
        summary = "No retrieval-generation evaluation cases were executed."
    else:
        summary = (
            f"Supported {supported_count}/{total_cases} case(s), "
            f"refused {refused_count}/{total_cases}, "
            f"citation-correct {citation_correct_count}/{total_cases}, "
            f"errors {execution_error_count}."
        )
    return EvaluationAnswerResultSummary(
        total_cases=total_cases,
        supported_count=supported_count,
        refused_count=refused_count,
        citation_correct_count=citation_correct_count,
        execution_error_count=execution_error_count,
        summary=summary,
    )


def _persist_bad_cases(
    *,
    payload: EvaluationExecutionRequest,
    dataset_cases,
    run: EvaluationRunRecord,
    answer_case_results: list[EvaluationAnswerCaseResult],
    evaluation_store: EvaluationStore,
) -> list[BadCaseRecord]:
    if not payload.persist_bad_cases:
        return []

    dataset_cases_by_id = {
        dataset_case.dataset_case_id: dataset_case
        for dataset_case in dataset_cases
    }
    persisted_bad_cases: list[BadCaseRecord] = []
    for answer_case_result in answer_case_results:
        if answer_case_result.citation_correct and answer_case_result.execution_error is None:
            continue
        dataset_case = dataset_cases_by_id[answer_case_result.dataset_case_id]
        persisted_bad_cases.append(
            create_bad_case(
                BadCaseRegistration(
                    environment=run.environment,
                    trace_id=answer_case_result.trace_id,
                    retrieval_trace_id=answer_case_result.trace_id,
                    question=dataset_case.question,
                    expected_answer=dataset_case.expected_answer,
                    actual_answer_summary=answer_case_result.answer_summary,
                    expected_document_refs=dataset_case.expected_document_refs,
                    actual_citation_refs=answer_case_result.citation_document_refs,
                    created_by=payload.initiated_by,
                    dataset_id=run.dataset_id,
                    dataset_case_id=dataset_case.dataset_case_id,
                    originating_run_id=run.run_id,
                    evaluation_mode=dataset_case.evaluation_mode,
                    top_k=payload.top_k,
                    enabled_unit_levels=payload.enabled_unit_levels,
                    rerank_provider=payload.rerank_provider,
                    allow_rerank_fallback=payload.allow_rerank_fallback,
                    allow_generation_fallback=payload.allow_generation_fallback,
                    answer_supported=answer_case_result.answer_supported,
                    refusal_observed=answer_case_result.refusal_observed,
                    execution_error=answer_case_result.execution_error,
                    department=dataset_case.department,
                    classification=dataset_case.classification,
                    document_type=dataset_case.document_type,
                    question_type=dataset_case.question_type,
                ),
                evaluation_store=evaluation_store,
            )
        )
    return persisted_bad_cases


def _record_case_results(
    *,
    dataset_cases,
    retrieval_case_results: list[EvaluationRetrievalCaseResult],
    answer_case_results: list[EvaluationAnswerCaseResult],
    run: EvaluationRunRecord,
    evaluation_store: EvaluationStore,
) -> None:
    retrieval_results_by_case_id = {
        result.dataset_case_id: result
        for result in retrieval_case_results
    }
    answer_results_by_case_id = {
        result.dataset_case_id: result
        for result in answer_case_results
    }
    for dataset_case in dataset_cases:
        retrieval_result = retrieval_results_by_case_id.get(dataset_case.dataset_case_id)
        answer_result = answer_results_by_case_id.get(dataset_case.dataset_case_id)
        evaluation_store.record_case_result(
            run_id=run.run_id,
            payload=EvaluationCaseResultInput(
                dataset_case_id=dataset_case.dataset_case_id,
                department=dataset_case.department,
                document_type=dataset_case.document_type,
                question_type=dataset_case.question_type,
                recall_at_k=None if retrieval_result is None else retrieval_result.recall_at_k,
                mrr=None if retrieval_result is None else retrieval_result.mrr,
                ndcg_at_k=None if retrieval_result is None else retrieval_result.ndcg_at_k,
                hit_rate=None if retrieval_result is None else retrieval_result.hit_rate,
                answer_supported=None if answer_result is None else answer_result.answer_supported,
                refusal_observed=None if answer_result is None else answer_result.refusal_observed,
                citation_correct=None if answer_result is None else answer_result.citation_correct,
                answer_summary=None if answer_result is None else answer_result.answer_summary,
            ),
        )


def _candidate_references(recalled_candidates) -> list[DocumentReference]:
    return _unique_references(
        [
            DocumentReference(
                document_id=candidate.document_id,
                document_version_id=candidate.document_version_id,
            )
            for candidate in recalled_candidates
        ]
    )


def _citation_references(citations) -> list[DocumentReference]:
    return _unique_references(
        [
            DocumentReference(
                document_id=citation.document_id,
                document_version_id=citation.document_version_id,
            )
            for citation in citations
        ]
    )


def _unique_references(references: list[DocumentReference]) -> list[DocumentReference]:
    unique_references: list[DocumentReference] = []
    seen_keys: set[tuple[str, str]] = set()
    for reference in references:
        key = _reference_key(reference)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique_references.append(reference)
    return unique_references


def _reference_key(reference: DocumentReference) -> tuple[str, str]:
    return (reference.document_id, reference.document_version_id)


def _ndcg_at_k(
    *,
    ranked_refs: list[DocumentReference],
    expected_refs: list[DocumentReference],
    top_k: int,
) -> float:
    if not expected_refs:
        return 0.0
    expected_keys = {_reference_key(reference) for reference in expected_refs}
    dcg = 0.0
    for rank, reference in enumerate(ranked_refs[:top_k], start=1):
        if _reference_key(reference) in expected_keys:
            dcg += 1 / log2(rank + 1)

    ideal_hits = min(len(expected_refs), top_k)
    if ideal_hits == 0:
        return 0.0
    ideal_dcg = sum(1 / log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return 0.0 if ideal_dcg == 0 else dcg / ideal_dcg


def _is_citation_correct(
    *,
    expected_refs: list[DocumentReference],
    actual_refs: list[DocumentReference],
    refusal_expected: bool,
    refusal_observed: bool,
) -> bool:
    expected_keys = {_reference_key(reference) for reference in expected_refs}
    actual_keys = {_reference_key(reference) for reference in actual_refs}
    if refusal_expected and refusal_observed:
        return not actual_keys
    if not actual_keys:
        return False
    if not expected_keys:
        return False
    return actual_keys.issubset(expected_keys) and bool(actual_keys & expected_keys)


def _average(values) -> float:
    collected_values = list(values)
    if not collected_values:
        return 0.0
    return sum(collected_values) / len(collected_values)


def _build_trace_id(
    *,
    dataset_id: str,
    dataset_case_id: str,
    suffix: str,
) -> str:
    return f"{dataset_id}:{dataset_case_id}:{suffix}:{uuid4().hex[:8]}"


def _default_retrieval_fingerprint(payload: EvaluationExecutionRequest) -> str:
    enabled_levels = ",".join(level.value for level in payload.enabled_unit_levels)
    return f"top_k={payload.top_k};levels={enabled_levels}"


def _default_answer_fingerprint(payload: EvaluationExecutionRequest) -> str:
    return (
        f"provider={payload.rerank_provider};"
        f"rerank_fallback={payload.allow_rerank_fallback};"
        f"generation_fallback={payload.allow_generation_fallback}"
    )
