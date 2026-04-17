from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .document_models import DocumentReference
from .retrieval_contracts import RetrievalUnitLevel
from .settings import DeploymentEnvironment


EVALUATION_DATASET_ID_PATTERN = r"^evalds_[a-f0-9]{16}$"
EVALUATION_DATASET_CASE_ID_PATTERN = r"^evalcase_[a-f0-9]{16}$"
EVALUATION_RUN_ID_PATTERN = r"^evalrun_[a-f0-9]{16}$"
EVALUATION_METRIC_RESULT_ID_PATTERN = r"^metric_[a-f0-9]{16}$"
EVALUATION_CASE_RESULT_ID_PATTERN = r"^caseres_[a-f0-9]{16}$"
BAD_CASE_ID_PATTERN = r"^badcase_[a-f0-9]{16}$"
BAD_CASE_REPLAY_ID_PATTERN = r"^badreplay_[a-f0-9]{16}$"
GIT_COMMIT_PATTERN = r"^[0-9a-f]{7,40}$"


class EvaluationRunStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"


class EvaluationMetricCategory(StrEnum):
    RETRIEVAL = "retrieval"
    ANSWER = "answer"
    GLOBAL = "global"


class BadCaseStatus(StrEnum):
    OPEN = "open"
    IN_REGRESSION = "in_regression"
    RESOLVED = "resolved"


class BadCaseFailureOrigin(StrEnum):
    RETRIEVAL = "retrieval"
    GENERATION = "generation"
    MIXED = "mixed"


class BadCaseReplayStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class BadCaseComparisonOutcome(StrEnum):
    IMPROVED = "improved"
    DEGRADED = "degraded"
    UNRESOLVED = "unresolved"


class EvaluationDatasetCaseDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)
    expected_answer: str | None = None
    expected_document_refs: list[DocumentReference] = Field(default_factory=list)
    question_type: str = Field(min_length=1)
    department: str | None = None
    classification: str | None = None
    document_type: str | None = None
    evaluation_mode: str | None = None


class EvaluationDatasetDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeploymentEnvironment
    name: str = Field(min_length=1)
    description: str | None = None
    created_by: str = Field(min_length=1)
    source_label: str | None = None
    cases: list[EvaluationDatasetCaseDefinition] = Field(default_factory=list)


class EvaluationDatasetRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(pattern=EVALUATION_DATASET_ID_PATTERN)
    environment: DeploymentEnvironment
    name: str = Field(min_length=1)
    description: str | None = None
    created_by: str = Field(min_length=1)
    source_label: str | None = None
    case_count: int = Field(ge=0)
    created_at: datetime


class EvaluationDatasetCaseRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_case_id: str = Field(pattern=EVALUATION_DATASET_CASE_ID_PATTERN)
    dataset_id: str = Field(pattern=EVALUATION_DATASET_ID_PATTERN)
    question: str = Field(min_length=1)
    expected_answer: str | None = None
    expected_document_refs: list[DocumentReference] = Field(default_factory=list)
    question_type: str = Field(min_length=1)
    department: str | None = None
    classification: str | None = None
    document_type: str | None = None
    evaluation_mode: str | None = None
    created_at: datetime


class EvaluationDatasetSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset: EvaluationDatasetRecord
    cases: list[EvaluationDatasetCaseRecord] = Field(default_factory=list)


class EvaluationRunRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(pattern=EVALUATION_DATASET_ID_PATTERN)
    environment: DeploymentEnvironment
    initiated_by: str = Field(min_length=1)
    trigger: str = Field(min_length=1)
    status: EvaluationRunStatus = EvaluationRunStatus.COMPLETED
    git_commit: str | None = Field(default=None, pattern=GIT_COMMIT_PATTERN)
    retrieval_config_fingerprint: str | None = None
    rerank_config_fingerprint: str | None = None
    answer_config_fingerprint: str | None = None
    case_count: int | None = Field(default=None, ge=0)
    started_at: datetime | None = None
    completed_at: datetime | None = None


class EvaluationRunRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=EVALUATION_RUN_ID_PATTERN)
    dataset_id: str = Field(pattern=EVALUATION_DATASET_ID_PATTERN)
    environment: DeploymentEnvironment
    initiated_by: str = Field(min_length=1)
    trigger: str = Field(min_length=1)
    status: EvaluationRunStatus
    git_commit: str | None = Field(default=None, pattern=GIT_COMMIT_PATTERN)
    retrieval_config_fingerprint: str | None = None
    rerank_config_fingerprint: str | None = None
    answer_config_fingerprint: str | None = None
    case_count: int = Field(ge=0)
    started_at: datetime
    completed_at: datetime | None = None
    created_at: datetime

    @model_validator(mode="after")
    def validate_timeline(self) -> "EvaluationRunRecord":
        if self.completed_at and self.completed_at < self.started_at:
            raise ValueError("Evaluation runs cannot complete before they start.")
        return self


class EvaluationMetricResultInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_name: str = Field(min_length=1)
    metric_category: EvaluationMetricCategory
    metric_value: float
    sample_size: int = Field(default=0, ge=0)
    dimension_name: str | None = None
    dimension_value: str | None = None
    summary: str | None = None


class EvaluationMetricResultRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_result_id: str = Field(pattern=EVALUATION_METRIC_RESULT_ID_PATTERN)
    run_id: str = Field(pattern=EVALUATION_RUN_ID_PATTERN)
    metric_name: str = Field(min_length=1)
    metric_category: EvaluationMetricCategory
    metric_value: float
    sample_size: int = Field(ge=0)
    dimension_name: str | None = None
    dimension_value: str | None = None
    summary: str | None = None
    recorded_at: datetime


class EvaluationCaseResultInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_case_id: str = Field(pattern=EVALUATION_DATASET_CASE_ID_PATTERN)
    department: str | None = None
    document_type: str | None = None
    question_type: str | None = None
    recall_at_k: float | None = None
    mrr: float | None = None
    ndcg_at_k: float | None = None
    hit_rate: float | None = None
    answer_supported: bool | None = None
    refusal_observed: bool | None = None
    citation_correct: bool | None = None
    answer_summary: str | None = None


class EvaluationCaseResultRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_result_id: str = Field(pattern=EVALUATION_CASE_RESULT_ID_PATTERN)
    run_id: str = Field(pattern=EVALUATION_RUN_ID_PATTERN)
    dataset_case_id: str = Field(pattern=EVALUATION_DATASET_CASE_ID_PATTERN)
    department: str | None = None
    document_type: str | None = None
    question_type: str | None = None
    recall_at_k: float | None = None
    mrr: float | None = None
    ndcg_at_k: float | None = None
    hit_rate: float | None = None
    answer_supported: bool | None = None
    refusal_observed: bool | None = None
    citation_correct: bool | None = None
    answer_summary: str | None = None
    recorded_at: datetime


class BadCaseRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeploymentEnvironment
    trace_id: str = Field(min_length=1)
    retrieval_trace_id: str | None = None
    question: str = Field(min_length=1)
    expected_answer: str | None = None
    actual_answer_summary: str | None = None
    expected_document_refs: list[DocumentReference] = Field(default_factory=list)
    actual_citation_refs: list[DocumentReference] = Field(default_factory=list)
    created_by: str = Field(min_length=1)
    status: BadCaseStatus = BadCaseStatus.OPEN
    failure_origin_hint: BadCaseFailureOrigin | None = None
    dataset_id: str | None = Field(default=None, pattern=EVALUATION_DATASET_ID_PATTERN)
    dataset_case_id: str | None = Field(default=None, pattern=EVALUATION_DATASET_CASE_ID_PATTERN)
    originating_run_id: str | None = Field(default=None, pattern=EVALUATION_RUN_ID_PATTERN)
    evaluation_mode: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    enabled_unit_levels: list[RetrievalUnitLevel] = Field(
        default_factory=lambda: list(RetrievalUnitLevel)
    )
    rerank_provider: str = Field(default="rule_based", min_length=1)
    allow_rerank_fallback: bool = True
    allow_generation_fallback: bool = True
    answer_supported: bool | None = None
    refusal_observed: bool | None = None
    execution_error: str | None = None
    department: str | None = None
    classification: str | None = None
    document_type: str | None = None
    question_type: str | None = None

    @model_validator(mode="after")
    def validate_dataset_case_link(self) -> "BadCaseRegistration":
        if self.dataset_case_id and not self.dataset_id:
            raise ValueError("dataset_id is required when dataset_case_id is provided.")
        return self


class BadCaseRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bad_case_id: str = Field(pattern=BAD_CASE_ID_PATTERN)
    environment: DeploymentEnvironment
    trace_id: str = Field(min_length=1)
    retrieval_trace_id: str | None = None
    question: str = Field(min_length=1)
    expected_answer: str | None = None
    actual_answer_summary: str | None = None
    expected_document_refs: list[DocumentReference] = Field(default_factory=list)
    actual_citation_refs: list[DocumentReference] = Field(default_factory=list)
    created_by: str = Field(min_length=1)
    created_at: datetime
    status: BadCaseStatus
    failure_origin_hint: BadCaseFailureOrigin | None = None
    dataset_id: str | None = Field(default=None, pattern=EVALUATION_DATASET_ID_PATTERN)
    dataset_case_id: str | None = Field(default=None, pattern=EVALUATION_DATASET_CASE_ID_PATTERN)
    originating_run_id: str | None = Field(default=None, pattern=EVALUATION_RUN_ID_PATTERN)
    evaluation_mode: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    enabled_unit_levels: list[RetrievalUnitLevel] = Field(default_factory=list)
    rerank_provider: str = Field(default="rule_based", min_length=1)
    allow_rerank_fallback: bool = True
    allow_generation_fallback: bool = True
    answer_supported: bool | None = None
    refusal_observed: bool | None = None
    execution_error: str | None = None
    department: str | None = None
    classification: str | None = None
    document_type: str | None = None
    question_type: str | None = None


class BadCaseReplayRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bad_case_replay_id: str = Field(pattern=BAD_CASE_REPLAY_ID_PATTERN)
    bad_case_id: str = Field(pattern=BAD_CASE_ID_PATTERN)
    environment: DeploymentEnvironment
    replayed_by: str = Field(min_length=1)
    git_commit: str | None = Field(default=None, pattern=GIT_COMMIT_PATTERN)
    replay_trace_id: str = Field(min_length=1)
    replay_retrieval_trace_id: str | None = None
    replay_answer_summary: str = Field(min_length=1)
    replay_citation_refs: list[DocumentReference] = Field(default_factory=list)
    replay_answer_supported: bool
    replay_refusal_observed: bool
    replay_status: BadCaseReplayStatus
    comparison_outcome: BadCaseComparisonOutcome | None = None
    baseline_score: int = Field(ge=0, le=2)
    replay_score: int = Field(ge=0, le=2)
    comparison_summary: str = Field(min_length=1)
    execution_error: str | None = None
    created_at: datetime
