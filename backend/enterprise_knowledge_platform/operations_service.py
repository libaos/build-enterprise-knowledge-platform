from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, datetime
from uuid import uuid4

from .document_models import DocumentRecord
from .ingestion_orchestrator import IngestionOrchestrator, IngestionSourceNotFoundError
from .operations_models import (
    OperationsAuditAction,
    OperationsAuditCollection,
    OperationsAuditRecord,
    OperationsAuditStatus,
    OperationsEnvironmentContext,
)
from .retrieval_contracts import RetrievalUnitLevel
from .retrieval_index import RetrievalIndexStore, RetrievalIndexVersionStatus
from .settings import AppSettings, DeploymentEnvironment


class OperationsManualOperationBlockedError(PermissionError):
    """Raised when configuration disables manual operations for a target environment."""


class OperationsService:
    def __init__(
        self,
        *,
        app_settings: AppSettings,
        ingestion_orchestrator: IngestionOrchestrator,
        retrieval_index: RetrievalIndexStore,
    ) -> None:
        self.app_settings = app_settings
        self.ingestion_orchestrator = ingestion_orchestrator
        self.retrieval_index = retrieval_index
        self.audit_records: "OrderedDict[str, OperationsAuditRecord]" = OrderedDict()

    def environment_context(self, environment: DeploymentEnvironment) -> OperationsEnvironmentContext:
        targets = self.app_settings.targets_for_environment(environment)
        return OperationsEnvironmentContext(
            environment=environment,
            storage_target=targets.storage_namespace,
            index_target=targets.index_namespace,
            manual_operations_enabled=self.app_settings.is_manual_operation_enabled(environment),
            confirmation_required=self.app_settings.requires_manual_operation_confirmation(environment),
        )

    def list_audits(self, *, environment: DeploymentEnvironment) -> OperationsAuditCollection:
        records = list(self.audit_records.values())
        records = [record for record in records if record.environment == environment.value]
        return OperationsAuditCollection(
            environment_context=self.environment_context(environment),
            records=records,
        )

    def reingest(
        self,
        *,
        requested_by: str,
        environment: DeploymentEnvironment,
        confirmed_environment: str,
        document_id: str | None,
        source_id: str | None,
        note: str | None,
    ) -> tuple[OperationsAuditRecord, list]:
        self._ensure_manual_operation_allowed(environment)
        if document_id is not None:
            jobs = [
                self.ingestion_orchestrator.reingest_document(
                    document_id,
                    environment=environment,
                )
            ]
            record = self._record(
                action=OperationsAuditAction.REINGEST,
                environment=environment,
                confirmed_environment=confirmed_environment,
                requested_by=requested_by,
                note=note,
                target_document_id=document_id,
                target_source_id=jobs[0].source_id,
                target_document_version_id=jobs[0].document_version_id,
                created_job_ids=[job.job_id for job in jobs],
            )
            return record, jobs

        source = self.ingestion_orchestrator.get_source(source_id)
        if source.source.environment != environment:
            raise IngestionSourceNotFoundError(source_id)
        jobs = self.ingestion_orchestrator.reingest_source(source_id)
        record = self._record(
            action=OperationsAuditAction.REINGEST,
            environment=environment,
            confirmed_environment=confirmed_environment,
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
        environment: DeploymentEnvironment,
        confirmed_environment: str,
        document_version_id: str,
        target_levels: list[RetrievalUnitLevel],
        note: str | None,
    ) -> tuple[OperationsAuditRecord, RetrievalIndexVersionStatus]:
        self._ensure_manual_operation_allowed(environment)
        index_status = self.retrieval_index.rebuild(
            document_version_id=document_version_id,
            target_levels=target_levels,
            environment=environment,
        )
        record = self._record(
            action=OperationsAuditAction.REBUILD_INDEX,
            environment=environment,
            confirmed_environment=confirmed_environment,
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
        environment: DeploymentEnvironment,
        confirmed_environment: str,
        document_id: str,
        note: str | None,
    ) -> tuple[OperationsAuditRecord, DocumentRecord]:
        self._ensure_manual_operation_allowed(environment)
        document = self.ingestion_orchestrator.offline_document(
            document_id,
            environment=environment,
        )
        self.retrieval_index.sync_document(
            environment=environment,
            document=document,
        )
        record = self._record(
            action=OperationsAuditAction.OFFLINE_DOCUMENT,
            environment=environment,
            confirmed_environment=confirmed_environment,
            requested_by=requested_by,
            note=note,
            target_document_id=document_id,
        )
        return record, document

    def rollback_document_version(
        self,
        *,
        requested_by: str,
        environment: DeploymentEnvironment,
        confirmed_environment: str,
        document_id: str,
        document_version_id: str,
        note: str | None,
    ) -> tuple[OperationsAuditRecord, DocumentRecord]:
        self._ensure_manual_operation_allowed(environment)
        document = self.ingestion_orchestrator.rollback_document_version(
            document_id=document_id,
            document_version_id=document_version_id,
            environment=environment,
        )
        self.retrieval_index.sync_document(
            environment=environment,
            document=document,
        )
        record = self._record(
            action=OperationsAuditAction.ROLLBACK_DOCUMENT_VERSION,
            environment=environment,
            confirmed_environment=confirmed_environment,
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
        environment: DeploymentEnvironment,
        confirmed_environment: str,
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
            environment=environment.value,
            confirmed_environment=confirmed_environment,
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

    def _ensure_manual_operation_allowed(self, environment: DeploymentEnvironment) -> None:
        if self.app_settings.is_manual_operation_enabled(environment):
            return
        raise OperationsManualOperationBlockedError(
            f"Manual operations are disabled for environment '{environment.value}'."
        )
