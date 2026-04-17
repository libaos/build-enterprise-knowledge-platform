from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field
from pydantic import model_validator

from .document_models import DocumentRecord, DocumentVersionRecord
from .evaluation_models import BadCaseRecord, EvaluationMetricResultRecord, EvaluationRunRecord
from .ingestion_models import IngestionJobRecord, RegisteredSourceDetail
from .retrieval_index import RetrievalIndexVersionStatus
from .retrieval_contracts import RetrievalUnitLevel
from .settings import DeploymentEnvironment
from .trace_models import IngestionTraceRecord, QueryTraceRecord


class OperationsEnvironmentContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeploymentEnvironment
    storage_target: str = Field(min_length=1)
    index_target: str = Field(min_length=1)
    manual_operations_enabled: bool
    confirmation_required: bool


class OperationsCollectionInventoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: RegisteredSourceDetail
    document_count: int = Field(ge=0)
    latest_job_id: str | None = None


class OperationsCollectionInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    collections: list[OperationsCollectionInventoryItem] = Field(default_factory=list)


class OperationsDocumentInventoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: DocumentRecord
    versions: list[DocumentVersionRecord] = Field(default_factory=list)


class OperationsDocumentInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    documents: list[OperationsDocumentInventoryItem] = Field(default_factory=list)


class OperationsJobInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    jobs: list[IngestionJobRecord] = Field(default_factory=list)


class OperationsFailureRecoveryContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    document_id: str
    document_version_id: str
    retry_count: int = Field(ge=0)
    latest_retry_job_id: str | None = None


class OperationsFailedJobInventoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job: IngestionJobRecord
    recovery_context: OperationsFailureRecoveryContext


class OperationsFailedJobInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    failed_jobs: list[OperationsFailedJobInventoryItem] = Field(default_factory=list)


class OperationsIndexInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    indexes: list[RetrievalIndexVersionStatus] = Field(default_factory=list)


class OperationsQueryTraceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record: QueryTraceRecord


class OperationsIngestionTraceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record: IngestionTraceRecord


class OperationsBadCaseCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bad_cases: list[BadCaseRecord] = Field(default_factory=list)


class OperationsEvaluationHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run: EvaluationRunRecord
    metric_results: list[EvaluationMetricResultRecord] = Field(default_factory=list)


class OperationsEvaluationHistory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    history: list[OperationsEvaluationHistoryItem] = Field(default_factory=list)


class OperationsAuditAction(StrEnum):
    REBUILD_INDEX = "rebuild_index"
    REINGEST = "reingest"
    OFFLINE_DOCUMENT = "offline_document"
    ROLLBACK_DOCUMENT_VERSION = "rollback_document_version"


class OperationsAuditStatus(StrEnum):
    SUCCEEDED = "succeeded"


class OperationsAuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: str = Field(min_length=1)
    action: OperationsAuditAction
    status: OperationsAuditStatus
    environment: str = Field(min_length=1)
    confirmed_environment: str = Field(min_length=1)
    requested_by: str = Field(min_length=1)
    requested_at: datetime
    target_source_id: str | None = None
    target_document_id: str | None = None
    target_document_version_id: str | None = None
    note: str | None = None
    created_job_ids: list[str] = Field(default_factory=list)


class OperationsAuditCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    records: list[OperationsAuditRecord] = Field(default_factory=list)


class OperationsEnvironmentConfirmationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_environment: DeploymentEnvironment
    confirmed_environment: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_environment_confirmation(self) -> "OperationsEnvironmentConfirmationPayload":
        if self.confirmed_environment != self.target_environment.value:
            raise ValueError(
                "confirmed_environment must exactly match target_environment for manual operations."
            )
        return self


class OperationsReingestRequest(OperationsEnvironmentConfirmationPayload):
    model_config = ConfigDict(extra="forbid")

    requested_by: str = Field(min_length=1)
    document_id: str | None = None
    source_id: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def validate_scope(self) -> "OperationsReingestRequest":
        if bool(self.document_id) == bool(self.source_id):
            raise ValueError("Reingest requests must target exactly one of document_id or source_id.")
        return self


class OperationsReingestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    operation: OperationsAuditRecord
    jobs: list[IngestionJobRecord] = Field(default_factory=list)


class OperationsIndexRebuildRequest(OperationsEnvironmentConfirmationPayload):
    model_config = ConfigDict(extra="forbid")

    requested_by: str = Field(min_length=1)
    document_version_id: str = Field(min_length=1)
    target_levels: list[RetrievalUnitLevel] = Field(
        default_factory=lambda: list(RetrievalUnitLevel)
    )
    note: str | None = None


class OperationsIndexRebuildResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    operation: OperationsAuditRecord
    index_status: RetrievalIndexVersionStatus


class OperationsDocumentControlPayload(OperationsEnvironmentConfirmationPayload):
    model_config = ConfigDict(extra="forbid")

    requested_by: str = Field(min_length=1)
    note: str | None = None


class OperationsDocumentRollbackPayload(OperationsDocumentControlPayload):
    target_document_version_id: str = Field(min_length=1)


class OperationsDocumentControlResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_context: OperationsEnvironmentContext
    operation: OperationsAuditRecord
    document: DocumentRecord
