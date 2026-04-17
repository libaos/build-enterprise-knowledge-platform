from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .document_models import DocumentRecord, DocumentVersionRecord
from .ingestion_models import IngestionJobRecord, RegisteredSourceDetail
from .retrieval_index import RetrievalIndexVersionStatus


class OperationsCollectionInventoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: RegisteredSourceDetail
    document_count: int = Field(ge=0)
    latest_job_id: str | None = None


class OperationsCollectionInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    collections: list[OperationsCollectionInventoryItem] = Field(default_factory=list)


class OperationsDocumentInventoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: DocumentRecord
    versions: list[DocumentVersionRecord] = Field(default_factory=list)


class OperationsDocumentInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    documents: list[OperationsDocumentInventoryItem] = Field(default_factory=list)


class OperationsJobInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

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

    failed_jobs: list[OperationsFailedJobInventoryItem] = Field(default_factory=list)


class OperationsIndexInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    indexes: list[RetrievalIndexVersionStatus] = Field(default_factory=list)
