from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from .settings import DeploymentEnvironment


class RetrievalPipelineStage(StrEnum):
    QUERY_NORMALIZATION = "query_normalization"
    POLICY_FILTERING = "policy_filtering"
    RECALL = "recall"
    FUSION = "fusion"
    RERANK = "rerank"


class QueryNormalizationAction(StrEnum):
    QUERY_REWRITE = "query_rewrite"
    SYNONYM_EXPANSION = "synonym_expansion"
    ACRONYM_EXPANSION = "acronym_expansion"
    TYPO_CORRECTION = "typo_correction"


class RetrievalStrategy(StrEnum):
    KEYWORD = "keyword"
    SEMANTIC = "semantic"
    METADATA = "metadata"
    STRUCTURED = "structured"


class RetrievalUnitLevel(StrEnum):
    SECTION = "section"
    CHUNK = "chunk"
    DOCUMENT = "document"


class RetrievalStageControls(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rerank_enabled: bool = True
    enabled_recall_strategies: list[RetrievalStrategy] = Field(
        default_factory=lambda: list(RetrievalStrategy)
    )
    enabled_recall_levels: list[RetrievalUnitLevel] = Field(
        default_factory=lambda: list(RetrievalUnitLevel)
    )


class RetrievalPolicyFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeploymentEnvironment
    departments: list[str] = Field(default_factory=list)
    document_types: list[str] = Field(default_factory=list)
    allowed_version_labels: list[str] = Field(default_factory=list)
    valid_at: datetime
    permission_scope: str = Field(min_length=1)


class RetrievalQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    stage_controls: RetrievalStageControls = Field(default_factory=RetrievalStageControls)
    policy_filters: RetrievalPolicyFilters


class QueryNormalizationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: QueryNormalizationAction
    input_text: str = Field(min_length=1)
    output_text: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class NormalizedQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    original_query: str = Field(min_length=1)
    normalized_query: str = Field(min_length=1)
    operations: list[QueryNormalizationRecord] = Field(default_factory=list)


class PolicyFilteringInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    normalized_query: str = Field(min_length=1)
    policy_filters: RetrievalPolicyFilters
    stage_controls: RetrievalStageControls


class FilteredRetrievalPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    normalized_query: str = Field(min_length=1)
    applied_filters: RetrievalPolicyFilters
    enabled_recall_strategies: list[RetrievalStrategy] = Field(default_factory=list)
    enabled_recall_levels: list[RetrievalUnitLevel] = Field(default_factory=list)


class RetrievedCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    document_version_id: str = Field(min_length=1)
    recall_strategy: RetrievalStrategy
    unit_level: RetrievalUnitLevel
    candidate_locator: str = Field(min_length=1)
    score: float
    trace_id: str = Field(min_length=1)


class RetrievedCandidateCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidates: list[RetrievedCandidate] = Field(default_factory=list)


class FusedCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    document_version_id: str = Field(min_length=1)
    representative_unit_level: RetrievalUnitLevel
    supporting_recall_strategies: list[RetrievalStrategy] = Field(default_factory=list)
    aggregated_score: float
    trace_id: str = Field(min_length=1)


class FusedCandidateCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidates: list[FusedCandidate] = Field(default_factory=list)


class RerankSourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recall_strategy: RetrievalStrategy
    candidate_locator: str = Field(min_length=1)
    original_score: float


class RerankedCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    document_version_id: str = Field(min_length=1)
    representative_unit_level: RetrievalUnitLevel
    rerank_score: float
    rerank_reason: str = Field(min_length=1)
    candidate_sources: list[RerankSourceRecord] = Field(default_factory=list)
    ranking_features: dict[str, float] = Field(default_factory=dict)
    rerank_provider: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)


class RerankedCandidateCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1)
    fallback_applied: bool = False
    candidates: list[RerankedCandidate] = Field(default_factory=list)


class RetrievalPipelineResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    normalized_query: NormalizedQuery
    filtered_plan: FilteredRetrievalPlan
    recalled_candidates: list[RetrievedCandidate] = Field(default_factory=list)
    fused_candidates: list[FusedCandidate] = Field(default_factory=list)
    reranked_candidates: list[RerankedCandidate] = Field(default_factory=list)


class RetrievalStageContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: RetrievalPipelineStage
    description: str = Field(min_length=1)
    input_schema: dict[str, object]
    output_schema: dict[str, object]
    required_trace_fields: list[str]
    fallback_behavior: str = Field(min_length=1)


class RetrievalPipelineContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage_order: list[RetrievalPipelineStage]
    supported_recall_strategies: list[RetrievalStrategy]
    supported_recall_levels: list[RetrievalUnitLevel]
    request_schema: dict[str, object]
    result_schema: dict[str, object]
    stage_contracts: list[RetrievalStageContract]


def build_retrieval_pipeline_contract() -> RetrievalPipelineContract:
    return RetrievalPipelineContract(
        stage_order=[
            RetrievalPipelineStage.QUERY_NORMALIZATION,
            RetrievalPipelineStage.POLICY_FILTERING,
            RetrievalPipelineStage.RECALL,
            RetrievalPipelineStage.FUSION,
            RetrievalPipelineStage.RERANK,
        ],
        supported_recall_strategies=list(RetrievalStrategy),
        supported_recall_levels=list(RetrievalUnitLevel),
        request_schema=RetrievalQueryRequest.model_json_schema(),
        result_schema=RetrievalPipelineResult.model_json_schema(),
        stage_contracts=[
            RetrievalStageContract(
                stage=RetrievalPipelineStage.QUERY_NORMALIZATION,
                description="Normalize the raw query through rewrite, synonym, acronym, and typo handling before any recall.",
                input_schema=RetrievalQueryRequest.model_json_schema(),
                output_schema=NormalizedQuery.model_json_schema(),
                required_trace_fields=["trace_id", "original_query", "normalized_query", "operations"],
                fallback_behavior="If no normalization rule applies, preserve the original query and emit an empty operations list.",
            ),
            RetrievalStageContract(
                stage=RetrievalPipelineStage.POLICY_FILTERING,
                description="Bind environment, department, document-type, version, time, and permission filters before expensive retrieval work.",
                input_schema=PolicyFilteringInput.model_json_schema(),
                output_schema=FilteredRetrievalPlan.model_json_schema(),
                required_trace_fields=["trace_id", "applied_filters", "enabled_recall_strategies", "enabled_recall_levels"],
                fallback_behavior="If a filter dimension is not provided, default to an explicit empty allowlist rather than implicit cross-environment expansion.",
            ),
            RetrievalStageContract(
                stage=RetrievalPipelineStage.RECALL,
                description="Recall candidates through keyword, semantic, metadata, and structured strategies across section, chunk, and document levels.",
                input_schema=FilteredRetrievalPlan.model_json_schema(),
                output_schema=RetrievedCandidateCollection.model_json_schema(),
                required_trace_fields=["trace_id", "recall_strategy", "unit_level", "candidate_locator", "score"],
                fallback_behavior="If one recall strategy or unit level is disabled, the remaining enabled paths continue to produce a valid candidate set.",
            ),
            RetrievalStageContract(
                stage=RetrievalPipelineStage.FUSION,
                description="Fuse heterogeneous recall candidates into a comparable result set before rerank.",
                input_schema=RetrievedCandidateCollection.model_json_schema(),
                output_schema=FusedCandidateCollection.model_json_schema(),
                required_trace_fields=["trace_id", "supporting_recall_strategies", "aggregated_score"],
                fallback_behavior="If only one recall path contributes candidates, fusion preserves that path instead of forcing hybrid-only output.",
            ),
            RetrievalStageContract(
                stage=RetrievalPipelineStage.RERANK,
                description="Apply strong rerank after fusion while preserving the filtered and fused evidence trail for downstream answer and evaluation use.",
                input_schema=FusedCandidateCollection.model_json_schema(),
                output_schema=RerankedCandidateCollection.model_json_schema(),
                required_trace_fields=["trace_id", "candidate_sources", "ranking_features", "rerank_score", "rerank_reason"],
                fallback_behavior="If rerank is disabled, the fused candidate order remains the authoritative baseline result set.",
            ),
        ],
    )
