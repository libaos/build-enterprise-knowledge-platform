from __future__ import annotations

from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .answer_service import (
    RetrievalGenerationAnswerRequest,
    RuleBasedAnswerComposer,
    build_retrieval_generation_answer,
)
from .document_models import DocumentReference
from .evaluation_failure_attribution import attribute_failure_context
from .evaluation_models import (
    BAD_CASE_ID_PATTERN,
    BAD_CASE_REPLAY_ID_PATTERN,
    GIT_COMMIT_PATTERN,
    BadCaseComparisonOutcome,
    BadCaseRecord,
    BadCaseRegistration,
    BadCaseReplayRecord,
    BadCaseReplayStatus,
)
from .evaluation_store import EvaluationStore
from .retrieval_index import RetrievalIndexStore
from .retrieval_rerank import RetrievalReranker
from .trace_store import TraceStore


class BadCaseReplayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    replayed_by: str = Field(min_length=1)
    git_commit: str | None = Field(default=None, pattern=GIT_COMMIT_PATTERN)


class BadCaseReplayResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bad_case: BadCaseRecord
    replay: BadCaseReplayRecord


class BadCaseReplayCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bad_case: BadCaseRecord
    replays: list[BadCaseReplayRecord] = Field(default_factory=list)


def create_bad_case(
    payload: BadCaseRegistration,
    *,
    evaluation_store: EvaluationStore,
) -> BadCaseRecord:
    if payload.failure_origin_hint is None:
        report = attribute_failure_context(
            expected_refs=payload.expected_document_refs,
            actual_refs=payload.actual_citation_refs,
            expected_answer=payload.expected_answer,
            actual_answer_summary=payload.actual_answer_summary,
            question_type=payload.question_type,
            answer_supported=payload.answer_supported,
            refusal_observed=payload.refusal_observed,
            execution_error=payload.execution_error,
        )
        payload = payload.model_copy(update={"failure_origin_hint": report.failure_origin})
    return evaluation_store.record_bad_case(payload)


def replay_bad_case(
    bad_case_id: str,
    payload: BadCaseReplayRequest,
    *,
    evaluation_store: EvaluationStore,
    retrieval_index: RetrievalIndexStore,
    retrieval_reranker: RetrievalReranker,
    answer_composer: RuleBasedAnswerComposer,
    trace_store: TraceStore | None = None,
) -> BadCaseReplayResponse:
    bad_case = evaluation_store.get_bad_case(bad_case_id)
    baseline_score = _case_score(
        expected_refs=bad_case.expected_document_refs,
        actual_refs=bad_case.actual_citation_refs,
        refusal_expected=_refusal_expected(bad_case.question_type),
        answer_supported=bad_case.answer_supported,
        refusal_observed=bad_case.refusal_observed,
        execution_error=bad_case.execution_error,
    )
    replay_trace_id = f"{bad_case.bad_case_id}:replay:{uuid4().hex[:8]}"

    if bad_case.evaluation_mode != "retrieval_generation":
        replay = BadCaseReplayRecord(
            bad_case_replay_id=_new_replay_id(),
            bad_case_id=bad_case.bad_case_id,
            environment=bad_case.environment,
            replayed_by=payload.replayed_by,
            git_commit=payload.git_commit,
            replay_trace_id=replay_trace_id,
            replay_retrieval_trace_id=replay_trace_id,
            replay_answer_summary="Replay failed because the bad case did not carry a supported evaluation mode.",
            replay_citation_refs=[],
            replay_answer_supported=False,
            replay_refusal_observed=False,
            replay_status=BadCaseReplayStatus.FAILED,
            comparison_outcome=None,
            baseline_score=baseline_score,
            replay_score=0,
            comparison_summary=f"Replay failed for unsupported evaluation mode '{bad_case.evaluation_mode}'.",
            execution_error=f"Unsupported evaluation mode '{bad_case.evaluation_mode}'.",
            created_at=_now(),
        )
        return BadCaseReplayResponse(
            bad_case=bad_case,
            replay=evaluation_store.record_bad_case_replay(replay),
        )

    try:
        response = build_retrieval_generation_answer(
            RetrievalGenerationAnswerRequest(
                trace_id=replay_trace_id,
                query=bad_case.question,
                environment=bad_case.environment,
                enabled_unit_levels=bad_case.enabled_unit_levels,
                top_k=bad_case.top_k,
                rerank_provider=bad_case.rerank_provider,
                allow_rerank_fallback=bad_case.allow_rerank_fallback,
                allow_generation_fallback=bad_case.allow_generation_fallback,
            ),
            retrieval_index=retrieval_index,
            retrieval_reranker=retrieval_reranker,
            answer_composer=answer_composer,
            trace_store=trace_store,
        )
        replay_citation_refs = _citation_references(response.citations)
        replay_answer_supported = response.answer_supported
        replay_refusal_observed = not response.answer_supported
        replay_score = _case_score(
            expected_refs=bad_case.expected_document_refs,
            actual_refs=replay_citation_refs,
            refusal_expected=_refusal_expected(bad_case.question_type),
            answer_supported=replay_answer_supported,
            refusal_observed=replay_refusal_observed,
            execution_error=None,
        )
        comparison_outcome = _comparison_outcome(
            baseline_score=baseline_score,
            replay_score=replay_score,
        )
        comparison_summary = (
            f"Baseline score {baseline_score} vs replay score {replay_score}: "
            f"{comparison_outcome.value}."
        )
        replay = BadCaseReplayRecord(
            bad_case_replay_id=_new_replay_id(),
            bad_case_id=bad_case.bad_case_id,
            environment=bad_case.environment,
            replayed_by=payload.replayed_by,
            git_commit=payload.git_commit,
            replay_trace_id=replay_trace_id,
            replay_retrieval_trace_id=replay_trace_id,
            replay_answer_summary=response.answer_text or response.refusal_reason or "No replay answer output.",
            replay_citation_refs=replay_citation_refs,
            replay_answer_supported=replay_answer_supported,
            replay_refusal_observed=replay_refusal_observed,
            replay_status=BadCaseReplayStatus.SUCCEEDED,
            comparison_outcome=comparison_outcome,
            baseline_score=baseline_score,
            replay_score=replay_score,
            comparison_summary=comparison_summary,
            execution_error=None,
            created_at=_now(),
        )
    except Exception as exc:
        replay = BadCaseReplayRecord(
            bad_case_replay_id=_new_replay_id(),
            bad_case_id=bad_case.bad_case_id,
            environment=bad_case.environment,
            replayed_by=payload.replayed_by,
            git_commit=payload.git_commit,
            replay_trace_id=replay_trace_id,
            replay_retrieval_trace_id=replay_trace_id,
            replay_answer_summary="Replay execution failed before an answer summary was produced.",
            replay_citation_refs=[],
            replay_answer_supported=False,
            replay_refusal_observed=False,
            replay_status=BadCaseReplayStatus.FAILED,
            comparison_outcome=None,
            baseline_score=baseline_score,
            replay_score=0,
            comparison_summary=f"Replay failed and was persisted with error: {exc}.",
            execution_error=str(exc),
            created_at=_now(),
        )

    return BadCaseReplayResponse(
        bad_case=bad_case,
        replay=evaluation_store.record_bad_case_replay(replay),
    )


def list_bad_case_replays(
    bad_case_id: str,
    *,
    evaluation_store: EvaluationStore,
) -> BadCaseReplayCollection:
    return BadCaseReplayCollection(
        bad_case=evaluation_store.get_bad_case(bad_case_id),
        replays=evaluation_store.list_bad_case_replays(bad_case_id=bad_case_id),
    )


def _comparison_outcome(
    *,
    baseline_score: int,
    replay_score: int,
) -> BadCaseComparisonOutcome:
    if replay_score > baseline_score:
        return BadCaseComparisonOutcome.IMPROVED
    if replay_score < baseline_score:
        return BadCaseComparisonOutcome.DEGRADED
    return BadCaseComparisonOutcome.UNRESOLVED


def _case_score(
    *,
    expected_refs: list[DocumentReference],
    actual_refs: list[DocumentReference],
    refusal_expected: bool,
    answer_supported: bool | None,
    refusal_observed: bool | None,
    execution_error: str | None,
) -> int:
    if execution_error:
        return 0
    if _is_citation_correct(
        expected_refs=expected_refs,
        actual_refs=actual_refs,
        refusal_expected=refusal_expected,
        refusal_observed=bool(refusal_observed),
    ):
        return 2
    if answer_supported:
        return 1
    return 0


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


def _citation_references(citations) -> list[DocumentReference]:
    unique_references: list[DocumentReference] = []
    seen_keys: set[tuple[str, str]] = set()
    for citation in citations:
        reference = DocumentReference(
            document_id=citation.document_id,
            document_version_id=citation.document_version_id,
        )
        key = _reference_key(reference)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique_references.append(reference)
    return unique_references


def _reference_key(reference: DocumentReference) -> tuple[str, str]:
    return (reference.document_id, reference.document_version_id)


def _refusal_expected(question_type: str | None) -> bool:
    return (question_type or "").lower() == "refusal"


def _new_replay_id() -> str:
    return f"badreplay_{uuid4().hex[:16]}"


def _now():
    from datetime import UTC, datetime

    return datetime.now(tz=UTC)
