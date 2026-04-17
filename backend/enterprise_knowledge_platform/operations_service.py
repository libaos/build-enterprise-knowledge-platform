from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, datetime
from uuid import uuid4

from .document_models import DocumentRecord
from .ingestion_orchestrator import IngestionOrchestrator
from .operations_models import (
    OperationsAuditAction,
    OperationsAuditCollection,
    OperationsAuditRecord,
    OperationsAuditStatus,
)
from .retrieval_contracts import RetrievalUnitLevel
from .retrieval_index import RetrievalIndexStore, RetrievalIndexVersionStatus


class OperationsService:
    def __init__(
        self,
        *,
        ingestion_orchestrator: IngestionOrchestrator,
        retrieval_index: RetrievalIndexStore,
    ) -> None:
        self.ingestion_orchestrator = ingestion_orchestrator
        self.retrieval_index = retrieval_index
        self.audit_records: "OrderedDict[str, OperationsAuditRecord]" = OrderedDict()

    def list_audits(self, *, environment: str | None = None) -> OperationsAuditCollection:
        records = list(self.audit_records.values())
        if environment is not None:
            records = [record for record in records if record.environment == environment]
        return OperationsAuditCollection(records=records)

    def reingest(
        self,
        *,
        requested_by: str,
        document_id: str | None,
        source_id: str | None,
        note: str | None,
    ) -> tuple[OperationsAuditRecord, list]:
        if document_id is not None:
            jobs = [self.ingestion_orchestrator.reingest_document(document_id)]
            environment = jobs[0].environment.value
            record = self._record(
                action=OperationsAuditAction.REINGEST,
                environment=environment,
                requested_by=requested_by,
                note=note,
                target_document_id=document_id,
                target_source_id=jobs[0].source_id,
                target_document_version_id=jobs[0].document_version_id,
                created_job_ids=[job.job_id for job in jobs],
            )
            return record, jobs

        jobs = self.ingestion_orchestrator.reingest_source(source_id)
        environment = jobs[0].environment.value
        record = self._record(
            action=OperationsAuditAction.REINGEST,
            environment=environment,
            requested_by=requested_by,
            note=note,
            target_source_id=source_id,
            created_job_ids=[job.job_id for job in jobs],
        )
        return record, jobs

    def rebuild_index(
        self,
        *,
        requested_by: str,
        document_version_id: str,
        target_levels: list[RetrievalUnitLevel],
        note: str | None,
    ) -> tuple[OperationsAuditRecord, RetrievalIndexVersionStatus]:
        index_status = self.retrieval_index.rebuild(
            document_version_id=document_version_id,
            target_levels=target_levels,
        )
        environment = self.retrieval_index.environment_for_version(document_version_id).value
        record = self._record(
            action=OperationsAuditAction.REBUILD_INDEX,
            environment=environment,
            requested_by=requested_by,
            note=note,
            target_document_id=index_status.document_id,
            target_document_version_id=document_version_id,
        )
        return record, index_status

    def offline_document(
        self,
        *,
        requested_by: str,
        document_id: str,
        note: str | None,
    ) -> tuple[OperationsAuditRecord, DocumentRecord]:
        document = self.ingestion_orchestrator.offline_document(document_id)
        if document_id in self.retrieval_index.documents:
            self.retrieval_index.documents[document_id] = document
        environment = self.ingestion_orchestrator.latest_environment_for_document(document_id).value
        record = self._record(
            action=OperationsAuditAction.OFFLINE_DOCUMENT,
            environment=environment,
            requested_by=requested_by,
            note=note,
            target_document_id=document_id,
        )
        return record, document

    def rollback_document_version(
        self,
        *,
        requested_by: str,
        document_id: str,
        document_version_id: str,
        note: str | None,
    ) -> tuple[OperationsAuditRecord, DocumentRecord]:
        document = self.ingestion_orchestrator.rollback_document_version(
            document_id=document_id,
            document_version_id=document_version_id,
        )
        if document_id in self.retrieval_index.documents:
            self.retrieval_index.documents[document_id] = document
        environment = self.ingestion_orchestrator.latest_environment_for_document(document_id).value
        record = self._record(
            action=OperationsAuditAction.ROLLBACK_DOCUMENT_VERSION,
            environment=environment,
            requested_by=requested_by,
            note=note,
            target_document_id=document_id,
            target_document_version_id=document_version_id,
        )
        return record, document

    def _record(
        self,
        *,
        action: OperationsAuditAction,
        environment: str,
        requested_by: str,
        note: str | None,
        target_source_id: str | None = None,
        target_document_id: str | None = None,
        target_document_version_id: str | None = None,
        created_job_ids: list[str] | None = None,
    ) -> OperationsAuditRecord:
        record = OperationsAuditRecord(
            operation_id=f"op_{uuid4().hex[:16]}",
            action=action,
            status=OperationsAuditStatus.SUCCEEDED,
            environment=environment,
            requested_by=requested_by,
            requested_at=datetime.now(tz=UTC),
            target_source_id=target_source_id,
            target_document_id=target_document_id,
            target_document_version_id=target_document_version_id,
            note=note,
            created_job_ids=created_job_ids or [],
        )
        self.audit_records[record.operation_id] = record
        return record
