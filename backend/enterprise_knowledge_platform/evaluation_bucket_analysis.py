from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from .evaluation_models import EvaluationCaseResultRecord, EvaluationRunRecord
from .evaluation_store import EvaluationStore


class EvaluationBucketDimension(StrEnum):
    DEPARTMENT = "department"
    DOCUMENT_TYPE = "document_type"
    QUESTION_TYPE = "question_type"


class EvaluationBucketFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department: str | None = None
    document_type: str | None = None
    question_type: str | None = None


class EvaluationBucketMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_count: int = Field(ge=0)
    recall_at_k: float = 0.0
    mrr: float = 0.0
    ndcg_at_k: float = 0.0
    hit_rate: float = 0.0
    refusal_rate: float = 0.0
    citation_correctness: float = 0.0


class EvaluationMetricBucket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension_name: EvaluationBucketDimension
    dimension_value: str
    metrics: EvaluationBucketMetrics


class EvaluationBucketAnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run: EvaluationRunRecord
    group_by: EvaluationBucketDimension
    filters: EvaluationBucketFilters
    total_case_count: int = Field(ge=0)
    buckets: list[EvaluationMetricBucket] = Field(default_factory=list)


def analyze_buckets(
    *,
    run_id: str,
    group_by: EvaluationBucketDimension,
    filters: EvaluationBucketFilters,
    evaluation_store: EvaluationStore,
) -> EvaluationBucketAnalysisResponse:
    run = evaluation_store.get_run(run_id)
    case_results = evaluation_store.list_case_results(run_id=run_id)
    filtered_case_results = [
        result
        for result in case_results
        if _matches_filters(result=result, filters=filters)
    ]
    grouped_case_results: dict[str, list[EvaluationCaseResultRecord]] = {}
    for case_result in filtered_case_results:
        dimension_value = getattr(case_result, group_by.value) or "unknown"
        grouped_case_results.setdefault(dimension_value, []).append(case_result)

    buckets = [
        EvaluationMetricBucket(
            dimension_name=group_by,
            dimension_value=dimension_value,
            metrics=_bucket_metrics(bucket_case_results),
        )
        for dimension_value, bucket_case_results in sorted(grouped_case_results.items())
    ]
    return EvaluationBucketAnalysisResponse(
        run=run,
        group_by=group_by,
        filters=filters,
        total_case_count=len(filtered_case_results),
        buckets=buckets,
    )


def _matches_filters(
    *,
    result: EvaluationCaseResultRecord,
    filters: EvaluationBucketFilters,
) -> bool:
    if filters.department is not None and result.department != filters.department:
        return False
    if filters.document_type is not None and result.document_type != filters.document_type:
        return False
    if filters.question_type is not None and result.question_type != filters.question_type:
        return False
    return True


def _bucket_metrics(case_results: list[EvaluationCaseResultRecord]) -> EvaluationBucketMetrics:
    return EvaluationBucketMetrics(
        case_count=len(case_results),
        recall_at_k=_average(result.recall_at_k for result in case_results if result.recall_at_k is not None),
        mrr=_average(result.mrr for result in case_results if result.mrr is not None),
        ndcg_at_k=_average(result.ndcg_at_k for result in case_results if result.ndcg_at_k is not None),
        hit_rate=_average(result.hit_rate for result in case_results if result.hit_rate is not None),
        refusal_rate=_average(
            1.0 if result.refusal_observed else 0.0
            for result in case_results
            if result.refusal_observed is not None
        ),
        citation_correctness=_average(
            1.0 if result.citation_correct else 0.0
            for result in case_results
            if result.citation_correct is not None
        ),
    )


def _average(values) -> float:
    collected_values = list(values)
    if not collected_values:
        return 0.0
    return round(sum(collected_values) / len(collected_values), 6)
