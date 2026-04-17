from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, datetime
from uuid import uuid4

from .document_models import DocumentLifecycleStatus, DocumentRecord, DocumentVersionRecord
from .ingestion_models import (
    canonical_source_id,
    DeduplicationStatus,
    DirectorySourceRegistrationPayload,
    IncrementalSyncRequest,
    IngestionJobRecord,
    IngestionJobStatus,
    IngestionVersionPayload,
    IngestionWorkflowKind,
    RegisteredSourceDetail,
    ScheduledSourceRegistrationPayload,
    SourceRecord,
    SourceRegistrationStatus,
)
from .settings import DeploymentEnvironment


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


class IngestionSourceNotFoundError(KeyError):
    """Raised when a requested source registration does not exist."""


class IngestionSourceRegistrationError(ValueError):
    """Raised when a source registration conflicts with an existing workflow."""


class IngestionDocumentNotFoundError(KeyError):
    """Raised when a requested document record does not exist."""


class IngestionDocumentVersionNotFoundError(KeyError):
    """Raised when a requested document version record does not exist."""


class IngestionOrchestrator:
    def __init__(self) -> None:
        self.sources: dict[str, SourceRecord] = {}
        self.source_registrations: "OrderedDict[str, RegisteredSourceDetail]" = OrderedDict()
        self.documents: dict[tuple[DeploymentEnvironment, str], DocumentRecord] = {}
        self.document_versions: dict[tuple[DeploymentEnvironment, str], DocumentVersionRecord] = {}
        self.jobs: "OrderedDict[str, IngestionJobRecord]" = OrderedDict()

    def enqueue_manual_upload(self, payload: IngestionVersionPayload) -> IngestionJobRecord:
        if payload.workflow_kind != IngestionWorkflowKind.MANUAL_UPLOAD:
            raise IngestionStateTransitionError("Manual upload endpoint only accepts the manual_upload workflow kind.")
        return self._enqueue_version_payload(payload)

    def register_directory_source(self, payload: DirectorySourceRegistrationPayload) -> RegisteredSourceDetail:
        return self._register_source(
            environment=payload.environment,
            source_type=payload.source_type,
            source_key=payload.source_key,
            workflow_kind=IngestionWorkflowKind.DIRECTORY_SYNC,
            sync_cursor=payload.sync_cursor,
        )

    def register_scheduled_source(self, payload: ScheduledSourceRegistrationPayload) -> RegisteredSourceDetail:
        return self._register_source(
            environment=payload.environment,
            source_type=payload.source_type,
            source_key=payload.source_key,
            workflow_kind=IngestionWorkflowKind.SCHEDULED_SYNC,
            schedule=payload.schedule,
            sync_cursor=payload.sync_cursor,
        )

    def list_sources(
        self,
        *,
        environment: DeploymentEnvironment | None = None,
    ) -> list[RegisteredSourceDetail]:
        sources = list(self.source_registrations.values())
        if environment is None:
            return sources
        return [
            source
            for source in sources
            if source.source.environment == environment
        ]

    def get_source(self, source_id: str) -> RegisteredSourceDetail:
        try:
            return self.source_registrations[source_id]
        except KeyError as exc:
            raise IngestionSourceNotFoundError(source_id) from exc

    def enqueue_incremental_sync(
        self,
        source_id: str,
        payload: IncrementalSyncRequest,
    ) -> tuple[RegisteredSourceDetail, list[IngestionJobRecord], list[str]]:
        registration = self.get_source(source_id)
        jobs: list[IngestionJobRecord] = []
        skipped_document_source_keys: list[str] = []
        for change in payload.changes:
            version_payload = change.as_version_payload(source=registration.source)
            if self._has_succeeded_version(
                source_id=registration.source.source_id,
                document_version_id=version_payload.document_version_id(),
            ):
                skipped_document_source_keys.append(change.document_source_key)
                continue
            jobs.append(self._enqueue_version_payload(version_payload))
        updated_registration = registration.model_copy(update={"sync_cursor": payload.sync_cursor})
        self.source_registrations[source_id] = updated_registration
        return updated_registration, jobs, skipped_document_source_keys

    def list_jobs(
        self,
        *,
        environment: DeploymentEnvironment | None = None,
        status: IngestionJobStatus | None = None,
    ) -> list[IngestionJobRecord]:
        jobs = list(self.jobs.values())
        if environment is not None:
            jobs = [job for job in jobs if job.environment == environment]
        if status is not None:
            jobs = [job for job in jobs if job.status == status]
        return jobs

    def list_documents(self, *, environment: DeploymentEnvironment) -> list[DocumentRecord]:
        return [
            document
            for (document_environment, _), document in self.documents.items()
            if document_environment == environment
        ]

    def list_document_versions(
        self,
        *,
        environment: DeploymentEnvironment,
        document_id: str | None = None,
    ) -> list[DocumentVersionRecord]:
        versions = [
            version
            for (version_environment, _), version in self.document_versions.items()
            if version_environment == environment
            and (document_id is None or version.document_id == document_id)
        ]
        return sorted(
            versions,
            key=lambda version: (
                version.document_id,
                version.effective_at,
                version.version_label,
            ),
            reverse=True,
        )

    def list_active_versions(
        self,
        *,
        as_of: datetime | None = None,
        environment: DeploymentEnvironment | None = None,
    ) -> list[DocumentVersionRecord]:
        comparison_time = as_of or datetime.now(tz=UTC)
        active_versions: dict[tuple[DeploymentEnvironment, str], DocumentVersionRecord] = {}
        succeeded_version_ids = {
            (job.environment, job.document_version_id)
            for job in self.jobs.values()
            if job.status == IngestionJobStatus.SUCCEEDED
            and (environment is None or job.environment == environment)
        }
        for (version_environment, _), version in self.document_versions.items():
            if environment is not None and version_environment != environment:
                continue
            version_key = (version_environment, version.document_version_id)
            if version_key not in succeeded_version_ids:
                continue
            if not version.is_active_at(comparison_time):
                continue
            current_key = (version_environment, version.document_id)
            current = active_versions.get(current_key)
            if current is None or version.effective_at > current.effective_at:
                active_versions[current_key] = version
        return list(active_versions.values())

    def get_job(self, job_id: str) -> IngestionJobRecord:
        try:
            return self.jobs[job_id]
        except KeyError as exc:
            raise IngestionNotFoundError(job_id) from exc

    def get_document(
        self,
        document_id: str,
        *,
        environment: DeploymentEnvironment,
    ) -> DocumentRecord:
        try:
            return self.documents[(environment, document_id)]
        except KeyError as exc:
            raise IngestionDocumentNotFoundError(document_id) from exc

    def get_document_version(
        self,
        document_version_id: str,
        *,
        environment: DeploymentEnvironment,
    ) -> DocumentVersionRecord:
        try:
            return self.document_versions[(environment, document_version_id)]
        except KeyError as exc:
            raise IngestionDocumentVersionNotFoundError(document_version_id) from exc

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

    def reingest_document(
        self,
        document_id: str,
        *,
        environment: DeploymentEnvironment,
    ) -> IngestionJobRecord:
        previous_job = next(
            (
                job
                for job in reversed(self.jobs.values())
                if job.document_id == document_id and job.environment == environment
            ),
            None,
        )
        if previous_job is None:
            raise IngestionDocumentNotFoundError(document_id)
        return self._enqueue_reingest_job(previous_job)

    def reingest_source(self, source_id: str) -> list[IngestionJobRecord]:
        if source_id not in self.sources:
            raise IngestionSourceNotFoundError(source_id)
        latest_jobs_by_document: "OrderedDict[str, IngestionJobRecord]" = OrderedDict()
        for job in self.jobs.values():
            if job.source_id == source_id:
                latest_jobs_by_document[job.document_id] = job
        if not latest_jobs_by_document:
            raise IngestionSourceNotFoundError(source_id)
        return [
            self._enqueue_reingest_job(job)
            for job in latest_jobs_by_document.values()
        ]

    def offline_document(
        self,
        document_id: str,
        *,
        environment: DeploymentEnvironment,
    ) -> DocumentRecord:
        document = self.get_document(document_id, environment=environment)
        updated_document = document.model_copy(
            update={
                "current_version_id": None,
                "lifecycle_status": DocumentLifecycleStatus.RETIRED,
            }
        )
        self.documents[(environment, document_id)] = updated_document
        return updated_document

    def rollback_document_version(
        self,
        *,
        document_id: str,
        document_version_id: str,
        environment: DeploymentEnvironment,
    ) -> DocumentRecord:
        document = self.get_document(document_id, environment=environment)
        version = self.get_document_version(document_version_id, environment=environment)
        if version.document_id != document_id:
            raise IngestionDocumentVersionNotFoundError(document_version_id)
        updated_document = document.model_copy(
            update={
                "current_version_id": document_version_id,
                "lifecycle_status": version.lifecycle_status,
            }
        )
        self.documents[(environment, document_id)] = updated_document
        return updated_document

    def _enqueue_version_payload(self, payload: IngestionVersionPayload) -> IngestionJobRecord:
        source = self._resolve_source_record(payload)
        base_document = payload.as_document_record()
        document_version = payload.as_document_version_record()
        document_key = (payload.environment, base_document.document_id)
        version_key = (payload.environment, document_version.document_version_id)
        document = self.documents.get(
            document_key,
            base_document.model_copy(update={"current_version_id": None}),
        )
        now = datetime.now(tz=UTC)
        deduplication_status = (
            DeduplicationStatus.DUPLICATE
            if self._is_duplicate_version(
                environment=payload.environment,
                version=document_version,
            )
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
        self.documents[document_key] = document
        if deduplication_status == DeduplicationStatus.UNIQUE:
            self.document_versions[version_key] = document_version
        self.jobs[job.job_id] = job
        return job

    def _transition(self, job: IngestionJobRecord, next_status: IngestionJobStatus, **updates) -> IngestionJobRecord:
        self._validate_transition(job.status, next_status)
        updated_job = job.model_copy(update={"status": next_status, **updates})
        self.jobs[job.job_id] = updated_job
        self._refresh_current_document_version(
            updated_job.document_id,
            environment=updated_job.environment,
        )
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

    def _register_source(
        self,
        *,
        environment,
        source_type: str,
        source_key: str,
        workflow_kind: IngestionWorkflowKind,
        schedule: str | None = None,
        sync_cursor: str | None = None,
    ) -> RegisteredSourceDetail:
        source = SourceRecord(
            source_id=canonical_source_id(
                environment=environment,
                source_type=source_type,
                source_key=source_key,
            ),
            environment=environment,
            source_type=source_type,
            source_key=source_key,
            workflow_kind=workflow_kind,
            registration_status=SourceRegistrationStatus.ACTIVE,
        )
        existing_registration = self.source_registrations.get(source.source_id)
        if existing_registration and existing_registration.source.workflow_kind != workflow_kind:
            raise IngestionSourceRegistrationError(
                "Registered sources must keep a stable workflow kind across repeated registrations."
            )
        existing_source = self.sources.get(source.source_id)
        if existing_source and existing_source.workflow_kind != workflow_kind:
            raise IngestionSourceRegistrationError(
                "Source workflow kind conflicts with an existing ingestion source record."
            )
        registration = RegisteredSourceDetail(
            source=source,
            schedule=schedule if workflow_kind == IngestionWorkflowKind.SCHEDULED_SYNC else None,
            sync_cursor=sync_cursor if sync_cursor is not None else (
                None if existing_registration is None else existing_registration.sync_cursor
            ),
        )
        self.sources[source.source_id] = source
        self.source_registrations[source.source_id] = registration
        return registration

    def _resolve_source_record(self, payload: IngestionVersionPayload) -> SourceRecord:
        existing_source = self.sources.get(payload.source_id())
        if existing_source is not None:
            return existing_source
        return SourceRecord(
            source_id=payload.source_id(),
            environment=payload.environment,
            source_type=payload.source_type,
            source_key=payload.source_key,
            workflow_kind=payload.workflow_kind,
            registration_status=SourceRegistrationStatus.ACTIVE,
        )

    def _has_succeeded_version(self, *, source_id: str, document_version_id: str) -> bool:
        return any(
            job.source_id == source_id
            and job.document_version_id == document_version_id
            and job.status == IngestionJobStatus.SUCCEEDED
            for job in self.jobs.values()
        )

    def _is_duplicate_version(
        self,
        *,
        environment: DeploymentEnvironment,
        version: DocumentVersionRecord,
    ) -> bool:
        return any(
            existing_environment == environment
            and existing_version.deduplication_key() == version.deduplication_key()
            for (existing_environment, _), existing_version in self.document_versions.items()
        )

    def _refresh_current_document_version(
        self,
        document_id: str,
        *,
        environment: DeploymentEnvironment,
    ) -> None:
        document_key = (environment, document_id)
        document = self.documents.get(document_key)
        if document is None:
            return
        active_versions = self.list_active_versions(environment=environment)
        current_version = next(
            (version for version in active_versions if version.document_id == document_id),
            None,
        )
        self.documents[document_key] = document.model_copy(
            update={
                "current_version_id": None if current_version is None else current_version.document_version_id,
                "lifecycle_status": (
                    DocumentLifecycleStatus.RETIRED
                    if current_version is None
                    else current_version.lifecycle_status
                ),
            }
        )

    def _enqueue_reingest_job(self, previous_job: IngestionJobRecord) -> IngestionJobRecord:
        source = self.sources.get(previous_job.source_id)
        if source is None:
            raise IngestionSourceNotFoundError(previous_job.source_id)
        document = self.get_document(
            previous_job.document_id,
            environment=previous_job.environment,
        )
        version = self.get_document_version(
            previous_job.document_version_id,
            environment=previous_job.environment,
        )
        document_source_key = None if document.source_key == source.source_key else document.source_key
        payload = IngestionVersionPayload(
            environment=previous_job.environment,
            source_type=source.source_type,
            source_key=source.source_key,
            document_source_key=document_source_key,
            workflow_kind=previous_job.workflow_kind,
            title=document.title,
            version_label=version.version_label,
            effective_at=version.effective_at,
            expires_at=version.expires_at,
            owner=version.owner,
            department=version.department,
            classification=version.classification,
            lifecycle_status=version.lifecycle_status,
        )
        return self._enqueue_version_payload(payload)
