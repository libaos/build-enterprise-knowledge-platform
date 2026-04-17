from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .document_models import (
    DOCUMENT_ID_PATTERN,
    DOCUMENT_VERSION_ID_PATTERN,
    DocumentLifecycleStatus,
    DocumentOwner,
    DocumentRecord,
    DocumentVersionRecord,
    canonical_document_id,
    canonical_document_version_id,
)
from .ingestion_contracts import SupportedSourceType, coerce_supported_source_type
from .settings import DeploymentEnvironment


SOURCE_ID_PATTERN = r"^src_[a-f0-9]{16}$"
JOB_ID_PATTERN = r"^job_[a-f0-9]{16}$"


def canonical_source_id(*, environment: DeploymentEnvironment, source_type: str, source_key: str) -> str:
    fingerprint = sha256(f"{environment.value}:{source_type}:{source_key}".encode("utf-8")).hexdigest()[:16]
    return f"src_{fingerprint}"


class SourceRegistrationStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    RETIRED = "retired"


class IngestionWorkflowKind(StrEnum):
    MANUAL_UPLOAD = "manual_upload"
    DIRECTORY_SYNC = "directory_sync"
    SCHEDULED_SYNC = "scheduled_sync"
    INCREMENTAL_SYNC = "incremental_sync"


class IngestionJobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    RETRIED = "retried"


class DeduplicationStatus(StrEnum):
    NOT_CHECKED = "not_checked"
    UNIQUE = "unique"
    DUPLICATE = "duplicate"


class SourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(pattern=SOURCE_ID_PATTERN)
    environment: DeploymentEnvironment
    source_type: SupportedSourceType
    source_key: str = Field(min_length=1)
    workflow_kind: IngestionWorkflowKind
    registration_status: SourceRegistrationStatus

    @field_validator("source_type", mode="before")
    @classmethod
    def validate_source_type(cls, value: SupportedSourceType | str) -> SupportedSourceType:
        return coerce_supported_source_type(value)


class RegisteredSourceDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: SourceRecord
    schedule: str | None = Field(default=None, min_length=1)
    sync_cursor: str | None = Field(default=None, min_length=1)


class DirectorySourceRegistrationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeploymentEnvironment
    source_type: SupportedSourceType
    source_key: str = Field(min_length=1)
    sync_cursor: str | None = Field(default=None, min_length=1)

    @field_validator("source_type", mode="before")
    @classmethod
    def validate_source_type(cls, value: SupportedSourceType | str) -> SupportedSourceType:
        return coerce_supported_source_type(value)


class ScheduledSourceRegistrationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeploymentEnvironment
    source_type: SupportedSourceType
    source_key: str = Field(min_length=1)
    schedule: str = Field(min_length=1)
    sync_cursor: str | None = Field(default=None, min_length=1)

    @field_validator("source_type", mode="before")
    @classmethod
    def validate_source_type(cls, value: SupportedSourceType | str) -> SupportedSourceType:
        return coerce_supported_source_type(value)


class IngestionVersionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeploymentEnvironment
    source_type: SupportedSourceType
    source_key: str = Field(min_length=1)
    document_source_key: str | None = Field(default=None, min_length=1)
    workflow_kind: IngestionWorkflowKind
    title: str = Field(min_length=1)
    version_label: str = Field(min_length=1)
    effective_at: datetime
    expires_at: datetime | None = None
    owner: DocumentOwner
    department: str = Field(min_length=1)
    classification: str = Field(min_length=1)
    lifecycle_status: DocumentLifecycleStatus

    @field_validator("source_type", mode="before")
    @classmethod
    def validate_source_type(cls, value: SupportedSourceType | str) -> SupportedSourceType:
        return coerce_supported_source_type(value)

    def source_id(self) -> str:
        return canonical_source_id(
            environment=self.environment,
            source_type=self.source_type,
            source_key=self.source_key,
        )

    def effective_document_source_key(self) -> str:
        return self.document_source_key or self.source_key

    def document_id(self) -> str:
        return canonical_document_id(
            source_type=self.source_type,
            source_key=self.effective_document_source_key(),
        )

    def document_version_id(self) -> str:
        return canonical_document_version_id(
            document_id=self.document_id(),
            version_label=self.version_label,
        )

    def as_document_record(self) -> DocumentRecord:
        return DocumentRecord(
            document_id=self.document_id(),
            title=self.title,
            source_type=self.source_type,
            source_key=self.effective_document_source_key(),
            owner=self.owner,
            department=self.department,
            classification=self.classification,
            lifecycle_status=self.lifecycle_status,
            current_version_id=self.document_version_id(),
        )

    def as_document_version_record(self) -> DocumentVersionRecord:
        return DocumentVersionRecord(
            document_id=self.document_id(),
            document_version_id=self.document_version_id(),
            version_label=self.version_label,
            effective_at=self.effective_at,
            expires_at=self.expires_at,
            owner=self.owner,
            department=self.department,
            classification=self.classification,
            source_type=self.source_type,
            lifecycle_status=self.lifecycle_status,
        )


class IncrementalSyncChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_source_key: str = Field(min_length=1)
    title: str = Field(min_length=1)
    version_label: str = Field(min_length=1)
    effective_at: datetime
    expires_at: datetime | None = None
    owner: DocumentOwner
    department: str = Field(min_length=1)
    classification: str = Field(min_length=1)
    lifecycle_status: DocumentLifecycleStatus

    def as_version_payload(self, *, source: SourceRecord) -> IngestionVersionPayload:
        return IngestionVersionPayload(
            environment=source.environment,
            source_type=source.source_type,
            source_key=source.source_key,
            document_source_key=self.document_source_key,
            workflow_kind=IngestionWorkflowKind.INCREMENTAL_SYNC,
            title=self.title,
            version_label=self.version_label,
            effective_at=self.effective_at,
            expires_at=self.expires_at,
            owner=self.owner,
            department=self.department,
            classification=self.classification,
            lifecycle_status=self.lifecycle_status,
        )


class IncrementalSyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sync_cursor: str = Field(min_length=1)
    changes: list[IncrementalSyncChange] = Field(default_factory=list)


class IngestionJobRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str = Field(pattern=JOB_ID_PATTERN)
    source_id: str = Field(pattern=SOURCE_ID_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    document_version_id: str = Field(pattern=DOCUMENT_VERSION_ID_PATTERN)
    environment: DeploymentEnvironment
    workflow_kind: IngestionWorkflowKind
    status: IngestionJobStatus
    retry_count: int = Field(ge=0)
    failure_reason: str | None = None
    deduplication_status: DeduplicationStatus = DeduplicationStatus.NOT_CHECKED
    previous_job_id: str | None = Field(default=None, pattern=JOB_ID_PATTERN)
    accepted_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_job_timeline(self) -> Self:
        if self.started_at and self.started_at < self.accepted_at:
            raise ValueError("Job start time cannot be earlier than the acceptance time.")
        if self.completed_at:
            comparison_start = self.started_at or self.accepted_at
            if self.completed_at < comparison_start:
                raise ValueError("Job completion time cannot precede the active job window.")
        if self.status == IngestionJobStatus.RETRIED and not self.previous_job_id:
            raise ValueError("Retried jobs must reference the previous job record.")
        return self
