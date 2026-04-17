from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, datetime
from uuid import uuid4

from .document_models import DocumentRecord, DocumentVersionRecord
from .ingestion_models import (
    DeduplicationStatus,
    IngestionJobRecord,
    IngestionJobStatus,
    IngestionVersionPayload,
    IngestionWorkflowKind,
    SourceRecord,
    SourceRegistrationStatus,
)


ALLOWED_JOB_TRANSITIONS = {
    IngestionJobStatus.QUEUED: {IngestionJobStatus.RUNNING, IngestionJobStatus.FAILED},
    IngestionJobStatus.RUNNING: {IngestionJobStatus.SUCCEEDED, IngestionJobStatus.FAILED},
    IngestionJobStatus.FAILED: {IngestionJobStatus.RETRIED},
    IngestionJobStatus.RETRIED: {IngestionJobStatus.RUNNING, IngestionJobStatus.FAILED},
    IngestionJobStatus.SUCCEEDED: set(),
}


class IngestionStateTransitionError(ValueError):
    """Raised when a job is asked to move outside the explicit state machine."""


class IngestionNotFoundError(KeyError):
    """Raised when a requested job record does not exist."""


class IngestionOrchestrator:
    def __init__(self) -> None:
        self.sources: dict[str, SourceRecord] = {}
        self.documents: dict[str, DocumentRecord] = {}
        self.document_versions: dict[str, DocumentVersionRecord] = {}
        self.jobs: "OrderedDict[str, IngestionJobRecord]" = OrderedDict()

    def enqueue_manual_upload(self, payload: IngestionVersionPayload) -> IngestionJobRecord:
        if payload.workflow_kind != IngestionWorkflowKind.MANUAL_UPLOAD:
            raise IngestionStateTransitionError("Manual upload endpoint only accepts the manual_upload workflow kind.")

        source = SourceRecord(
            source_id=payload.source_id(),
            environment=payload.environment,
            source_type=payload.source_type,
            source_key=payload.source_key,
            workflow_kind=payload.workflow_kind,
            registration_status=SourceRegistrationStatus.ACTIVE,
        )
        base_document = payload.as_document_record()
        document_version = payload.as_document_version_record()
        document = self.documents.get(
            base_document.document_id,
            base_document.model_copy(update={"current_version_id": None}),
        )
        now = datetime.now(tz=UTC)
        deduplication_status = (
            DeduplicationStatus.DUPLICATE
            if self._is_duplicate_version(document_version)
            else DeduplicationStatus.UNIQUE
        )
        job = IngestionJobRecord(
            job_id=self._new_job_id(),
            source_id=source.source_id,
            document_id=document.document_id,
            document_version_id=document_version.document_version_id,
            environment=payload.environment,
            workflow_kind=payload.workflow_kind,
            status=IngestionJobStatus.QUEUED,
            retry_count=0,
            deduplication_status=deduplication_status,
            accepted_at=now,
        )
        self.sources[source.source_id] = source
        self.documents[document.document_id] = document
        if deduplication_status == DeduplicationStatus.UNIQUE:
            self.document_versions[document_version.document_version_id] = document_version
        self.jobs[job.job_id] = job
        return job

    def list_jobs(self) -> list[IngestionJobRecord]:
        return list(self.jobs.values())

    def list_active_versions(self, *, as_of: datetime | None = None) -> list[DocumentVersionRecord]:
        comparison_time = as_of or datetime.now(tz=UTC)
        active_versions: dict[str, DocumentVersionRecord] = {}
        succeeded_version_ids = {
            job.document_version_id
            for job in self.jobs.values()
            if job.status == IngestionJobStatus.SUCCEEDED
        }
        for version in self.document_versions.values():
            if version.document_version_id not in succeeded_version_ids:
                continue
            if not version.is_active_at(comparison_time):
                continue
            current = active_versions.get(version.document_id)
            if current is None or version.effective_at > current.effective_at:
                active_versions[version.document_id] = version
        return list(active_versions.values())

    def get_job(self, job_id: str) -> IngestionJobRecord:
        try:
            return self.jobs[job_id]
        except KeyError as exc:
            raise IngestionNotFoundError(job_id) from exc

    def start_job(self, job_id: str) -> IngestionJobRecord:
        job = self.get_job(job_id)
        return self._transition(job, IngestionJobStatus.RUNNING, started_at=datetime.now(tz=UTC))

    def fail_job(
        self,
        job_id: str,
        *,
        reason: str,
        deduplication_status: DeduplicationStatus = DeduplicationStatus.NOT_CHECKED,
    ) -> IngestionJobRecord:
        job = self.get_job(job_id)
        return self._transition(
            job,
            IngestionJobStatus.FAILED,
            failure_reason=reason,
            deduplication_status=deduplication_status,
            completed_at=datetime.now(tz=UTC),
        )

    def succeed_job(
        self,
        job_id: str,
        *,
        deduplication_status: DeduplicationStatus,
    ) -> IngestionJobRecord:
        job = self.get_job(job_id)
        return self._transition(
            job,
            IngestionJobStatus.SUCCEEDED,
            failure_reason=None,
            deduplication_status=deduplication_status,
            completed_at=datetime.now(tz=UTC),
        )

    def retry_job(self, job_id: str, *, reason: str) -> IngestionJobRecord:
        previous_job = self.get_job(job_id)
        self._validate_transition(previous_job.status, IngestionJobStatus.RETRIED)
        retry_job = previous_job.model_copy(
            update={
                "job_id": self._new_job_id(),
                "status": IngestionJobStatus.RETRIED,
                "retry_count": previous_job.retry_count + 1,
                "failure_reason": reason,
                "deduplication_status": previous_job.deduplication_status,
                "previous_job_id": previous_job.job_id,
                "accepted_at": datetime.now(tz=UTC),
                "started_at": None,
                "completed_at": None,
            }
        )
        self.jobs[retry_job.job_id] = retry_job
        return retry_job

    def _transition(self, job: IngestionJobRecord, next_status: IngestionJobStatus, **updates) -> IngestionJobRecord:
        self._validate_transition(job.status, next_status)
        updated_job = job.model_copy(update={"status": next_status, **updates})
        self.jobs[job.job_id] = updated_job
        self._refresh_current_document_version(updated_job.document_id)
        return updated_job

    @staticmethod
    def _validate_transition(current_status: IngestionJobStatus, next_status: IngestionJobStatus) -> None:
        if next_status not in ALLOWED_JOB_TRANSITIONS[current_status]:
            raise IngestionStateTransitionError(
                f"Cannot transition ingestion job from '{current_status}' to '{next_status}'."
            )

    @staticmethod
    def _new_job_id() -> str:
        return f"job_{uuid4().hex[:16]}"

    def _is_duplicate_version(self, version: DocumentVersionRecord) -> bool:
        return any(
            existing_version.deduplication_key() == version.deduplication_key()
            for existing_version in self.document_versions.values()
        )

    def _refresh_current_document_version(self, document_id: str) -> None:
        document = self.documents.get(document_id)
        if document is None:
            return
        active_versions = self.list_active_versions()
        current_version = next(
            (version for version in active_versions if version.document_id == document_id),
            None,
        )
        self.documents[document_id] = document.model_copy(
            update={
                "current_version_id": None if current_version is None else current_version.document_version_id
            }
        )
