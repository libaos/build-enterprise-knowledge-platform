from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from .document_models import DocumentVersionRecord
from .retrieval_contracts import RetrievalPolicyFilters, RetrievalStrategy, RetrievalUnitLevel
from .settings import DeploymentEnvironment


PUBLIC_ACCESS_SCOPE = "public"


class PrefilterReason(StrEnum):
    ENVIRONMENT_MISMATCH = "environment_mismatch"
    DEPARTMENT_OUT_OF_SCOPE = "department_out_of_scope"
    DOCUMENT_TYPE_OUT_OF_SCOPE = "document_type_out_of_scope"
    VERSION_OUT_OF_SCOPE = "version_out_of_scope"
    NOT_CURRENTLY_ACTIVE = "not_currently_active"
    PERMISSION_DENIED = "permission_denied"


class PrefilterCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    environment: DeploymentEnvironment
    department: str = Field(min_length=1)
    document_type: str = Field(min_length=1)
    access_scope: str = Field(min_length=1)
    recall_strategy: RetrievalStrategy
    unit_level: RetrievalUnitLevel
    candidate_locator: str = Field(min_length=1)
    version: DocumentVersionRecord


class FilteredCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate: PrefilterCandidate
    reason: PrefilterReason


class RetrievalPrefilterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    filters: RetrievalPolicyFilters
    candidates: list[PrefilterCandidate] = Field(default_factory=list)


class RetrievalPrefilterResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    eligible_candidates: list[PrefilterCandidate] = Field(default_factory=list)
    filtered_candidates: list[FilteredCandidate] = Field(default_factory=list)


def apply_prefilters(payload: RetrievalPrefilterRequest) -> RetrievalPrefilterResponse:
    eligible_candidates: list[PrefilterCandidate] = []
    filtered_candidates: list[FilteredCandidate] = []
    valid_at = payload.filters.valid_at

    for candidate in payload.candidates:
        reason = _prefilter_reason(payload.filters, candidate, valid_at=valid_at)
        if reason is None:
            eligible_candidates.append(candidate)
        else:
            filtered_candidates.append(FilteredCandidate(candidate=candidate, reason=reason))

    return RetrievalPrefilterResponse(
        trace_id=payload.trace_id,
        eligible_candidates=eligible_candidates,
        filtered_candidates=filtered_candidates,
    )


def _prefilter_reason(
    filters: RetrievalPolicyFilters,
    candidate: PrefilterCandidate,
    *,
    valid_at,
) -> PrefilterReason | None:
    if candidate.environment != filters.environment:
        return PrefilterReason.ENVIRONMENT_MISMATCH
    if filters.departments and candidate.department not in filters.departments:
        return PrefilterReason.DEPARTMENT_OUT_OF_SCOPE
    if filters.document_types and candidate.document_type not in filters.document_types:
        return PrefilterReason.DOCUMENT_TYPE_OUT_OF_SCOPE
    if filters.allowed_version_labels and candidate.version.version_label not in filters.allowed_version_labels:
        return PrefilterReason.VERSION_OUT_OF_SCOPE
    if not candidate.version.is_active_at(valid_at):
        return PrefilterReason.NOT_CURRENTLY_ACTIVE
    if candidate.access_scope not in {PUBLIC_ACCESS_SCOPE, filters.permission_scope}:
        return PrefilterReason.PERMISSION_DENIED
    return None
