from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, datetime

from .answer_contracts import StructuredAnswerResponse
from .ingestion_models import IngestionJobRecord
from .retrieval_contracts import RetrievedCandidate, RerankedCandidate
from .settings import DeploymentEnvironment
from .trace_models import IngestionTraceEvent, IngestionTraceRecord, QueryTraceRecord


class QueryTraceNotFoundError(KeyError):
    """Raised when a query trace is missing."""


class IngestionTraceNotFoundError(KeyError):
    """Raised when an ingestion trace is missing."""


class TraceStore:
    def __init__(self) -> None:
        self.query_traces: "OrderedDict[str, QueryTraceRecord]" = OrderedDict()
        self.ingestion_traces: "OrderedDict[str, IngestionTraceRecord]" = OrderedDict()

    def record_query_trace(
        self,
        *,
        trace_id: str,
        environment: DeploymentEnvironment,
        query: str,
        response: StructuredAnswerResponse,
        retrieved_candidates: list[RetrievedCandidate],
        reranked_candidates: list[RerankedCandidate],
    ) -> QueryTraceRecord:
        record = QueryTraceRecord(
            trace_id=trace_id,
            environment=environment,
            query=query,
            mode=response.mode,
            retrieved_candidates=retrieved_candidates,
            reranked_candidates=reranked_candidates,
            response=response,
            recorded_at=datetime.now(tz=UTC),
        )
        self.query_traces[trace_id] = record
        return record

    def get_query_trace(self, trace_id: str) -> QueryTraceRecord:
        try:
            return self.query_traces[trace_id]
        except KeyError as exc:
            raise QueryTraceNotFoundError(trace_id) from exc

    def record_ingestion_event(
        self,
        *,
        trace_id: str,
        job: IngestionJobRecord,
    ) -> IngestionTraceRecord:
        event = IngestionTraceEvent(
            trace_id=trace_id,
            status=job.status,
            deduplication_status=job.deduplication_status,
            failure_reason=job.failure_reason,
            recorded_at=datetime.now(tz=UTC),
        )
        existing = self.ingestion_traces.get(job.job_id)
        if existing is None:
            record = IngestionTraceRecord(job=job, events=[event])
        else:
            record = existing.model_copy(
                update={
                    "job": job,
                    "events": [*existing.events, event],
                }
            )
        self.ingestion_traces[job.job_id] = record
        return record

    def get_ingestion_trace(self, job_id: str) -> IngestionTraceRecord:
        try:
            return self.ingestion_traces[job_id]
        except KeyError as exc:
            raise IngestionTraceNotFoundError(job_id) from exc
