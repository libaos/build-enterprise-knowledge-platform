from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .answer_contracts import AnswerMode, StructuredAnswerResponse
from .ingestion_models import DeduplicationStatus, IngestionJobRecord, IngestionJobStatus
from .retrieval_contracts import RetrievedCandidate, RerankedCandidate
from .settings import DeploymentEnvironment


class QueryTraceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    environment: DeploymentEnvironment
    query: str = Field(min_length=1)
    mode: AnswerMode
    retrieved_candidates: list[RetrievedCandidate] = Field(default_factory=list)
    reranked_candidates: list[RerankedCandidate] = Field(default_factory=list)
    response: StructuredAnswerResponse
    recorded_at: datetime


class IngestionTraceEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1)
    status: IngestionJobStatus
    deduplication_status: DeduplicationStatus
    failure_reason: str | None = None
    recorded_at: datetime


class IngestionTraceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job: IngestionJobRecord
    events: list[IngestionTraceEvent] = Field(default_factory=list)

