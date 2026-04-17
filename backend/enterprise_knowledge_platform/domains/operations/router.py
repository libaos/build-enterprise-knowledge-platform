from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from ...contracts import DomainCapability
from ...evaluation_store import EvaluationStore
from ...ingestion_orchestrator import (
    IngestionDocumentNotFoundError,
    IngestionDocumentVersionNotFoundError,
    IngestionOrchestrator,
    IngestionSourceNotFoundError,
)
from ...ingestion_models import IngestionJobStatus
from ...operations_models import (
    OperationsAuditCollection,
    OperationsDocumentControlPayload,
    OperationsDocumentControlResponse,
    OperationsDocumentRollbackPayload,
    OperationsCollectionInventory,
    OperationsCollectionInventoryItem,
    OperationsEvaluationHistory,
    OperationsEvaluationHistoryItem,
    OperationsBadCaseCollection,
    OperationsDocumentInventory,
    OperationsDocumentInventoryItem,
    OperationsFailedJobInventory,
    OperationsFailedJobInventoryItem,
    OperationsFailureRecoveryContext,
    OperationsIndexInventory,
    OperationsIngestionTraceResponse,
    OperationsIndexRebuildRequest,
    OperationsIndexRebuildResponse,
    OperationsJobInventory,
    OperationsQueryTraceResponse,
    OperationsReingestRequest,
    OperationsReingestResponse,
)
from ...operations_service import OperationsManualOperationBlockedError, OperationsService
from ...retrieval_index import RetrievalIndexStore
from ...retrieval_index import RetrievalIndexNotFoundError
from ...settings import DeploymentEnvironment
from ...trace_store import IngestionTraceNotFoundError, QueryTraceNotFoundError, TraceStore


def _ingestion_orchestrator(request: Request) -> IngestionOrchestrator:
    return request.app.state.ingestion_orchestrator


def _retrieval_index(request: Request) -> RetrievalIndexStore:
    return request.app.state.retrieval_index


def _operations_service(request: Request) -> OperationsService:
    return request.app.state.operations_service


def _evaluation_store(request: Request) -> EvaluationStore:
    return request.app.state.evaluation_store


def _trace_store(request: Request) -> TraceStore:
    return request.app.state.trace_store


def build_router() -> APIRouter:
    router = APIRouter(tags=["operations"])

    @router.get(
        "/capability",
        response_model=DomainCapability,
        summary="Operations inventory and control capability",
    )
    async def get_capability() -> DomainCapability:
        return DomainCapability(
            domain="operations",
            summary="Unified operations capability entrypoint for inventory, failure analysis, and future control APIs.",
        )

    @router.get(
        "/collections",
        response_model=OperationsCollectionInventory,
        summary="List registered collections and source registrations for a single environment",
    )
    async def list_collections(
        environment: DeploymentEnvironment,
        request: Request,
    ) -> OperationsCollectionInventory:
        orchestrator = _ingestion_orchestrator(request)
        jobs = orchestrator.list_jobs(environment=environment)
        jobs_by_source: dict[str, list] = {}
        for job in jobs:
            jobs_by_source.setdefault(job.source_id, []).append(job)

        collections = [
            OperationsCollectionInventoryItem(
                source=source,
                document_count=len({job.document_id for job in jobs_by_source.get(source.source.source_id, [])}),
                latest_job_id=(
                    None
                    if not jobs_by_source.get(source.source.source_id)
                    else jobs_by_source[source.source.source_id][-1].job_id
                ),
            )
            for source in orchestrator.list_sources(environment=environment)
        ]
        return OperationsCollectionInventory(
            environment_context=_operations_service(request).environment_context(environment),
            collections=collections,
        )

    @router.get(
        "/documents",
        response_model=OperationsDocumentInventory,
        summary="List documents with version and lifecycle context for one environment",
    )
    async def list_documents(
        environment: DeploymentEnvironment,
        request: Request,
    ) -> OperationsDocumentInventory:
        orchestrator = _ingestion_orchestrator(request)
        documents = [
            OperationsDocumentInventoryItem(
                document=document,
                versions=orchestrator.list_document_versions(
                    environment=environment,
                    document_id=document.document_id,
                ),
            )
            for document in orchestrator.list_documents(environment=environment)
        ]
        return OperationsDocumentInventory(
            environment_context=_operations_service(request).environment_context(environment),
            documents=documents,
        )

    @router.get(
        "/jobs",
        response_model=OperationsJobInventory,
        summary="List ingestion jobs for one environment",
    )
    async def list_jobs(
        environment: DeploymentEnvironment,
        request: Request,
    ) -> OperationsJobInventory:
        return OperationsJobInventory(
            environment_context=_operations_service(request).environment_context(environment),
            jobs=_ingestion_orchestrator(request).list_jobs(environment=environment)
        )

    @router.get(
        "/jobs/failed",
        response_model=OperationsFailedJobInventory,
        summary="List failed ingestion jobs with recovery context for one environment",
    )
    async def list_failed_jobs(
        environment: DeploymentEnvironment,
        request: Request,
    ) -> OperationsFailedJobInventory:
        orchestrator = _ingestion_orchestrator(request)
        jobs = orchestrator.list_jobs(environment=environment)
        failed_jobs = []
        for job in jobs:
            if job.status != IngestionJobStatus.FAILED:
                continue
            latest_retry_job_id = next(
                (
                    candidate.job_id
                    for candidate in reversed(jobs)
                    if candidate.previous_job_id == job.job_id
                ),
                None,
            )
            failed_jobs.append(
                OperationsFailedJobInventoryItem(
                    job=job,
                    recovery_context=OperationsFailureRecoveryContext(
                        source_id=job.source_id,
                        document_id=job.document_id,
                        document_version_id=job.document_version_id,
                        retry_count=job.retry_count,
                        latest_retry_job_id=latest_retry_job_id,
                    ),
                )
            )
        return OperationsFailedJobInventory(
            environment_context=_operations_service(request).environment_context(environment),
            failed_jobs=failed_jobs,
        )

    @router.get(
        "/indexes",
        response_model=OperationsIndexInventory,
        summary="List retrieval index status for one environment",
    )
    async def list_indexes(
        environment: DeploymentEnvironment,
        request: Request,
    ) -> OperationsIndexInventory:
        return OperationsIndexInventory(
            environment_context=_operations_service(request).environment_context(environment),
            indexes=_retrieval_index(request).list_version_statuses(environment=environment)
        )

    @router.get(
        "/traces/query/{trace_id}",
        response_model=OperationsQueryTraceResponse,
        summary="Fetch a persisted query trace with retrieval evidence and answer-chain context",
    )
    async def get_query_trace(trace_id: str, request: Request) -> OperationsQueryTraceResponse:
        try:
            record = _trace_store(request).get_query_trace(trace_id)
        except QueryTraceNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        return OperationsQueryTraceResponse(record=record)

    @router.get(
        "/traces/ingestion/{job_id}",
        response_model=OperationsIngestionTraceResponse,
        summary="Fetch a persisted ingestion trace for one job",
    )
    async def get_ingestion_trace(job_id: str, request: Request) -> OperationsIngestionTraceResponse:
        try:
            record = _trace_store(request).get_ingestion_trace(job_id)
        except IngestionTraceNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        return OperationsIngestionTraceResponse(record=record)

    @router.get(
        "/bad-cases",
        response_model=OperationsBadCaseCollection,
        summary="List persisted bad cases and optionally filter by originating evaluation run",
    )
    async def list_bad_cases(
        request: Request,
        originating_run_id: str | None = None,
    ) -> OperationsBadCaseCollection:
        return OperationsBadCaseCollection(
            bad_cases=_evaluation_store(request).list_bad_cases(
                originating_run_id=originating_run_id,
            )
        )

    @router.get(
        "/evaluations/runs",
        response_model=OperationsEvaluationHistory,
        summary="List persisted evaluation runs with their metric result history",
    )
    async def list_evaluation_runs(
        request: Request,
        run_id: str | None = None,
    ) -> OperationsEvaluationHistory:
        store = _evaluation_store(request)
        runs = store.list_runs()
        if run_id is not None:
            runs = [run for run in runs if run.run_id == run_id]
        return OperationsEvaluationHistory(
            history=[
                OperationsEvaluationHistoryItem(
                    run=run,
                    metric_results=store.list_metric_results(run_id=run.run_id),
                )
                for run in runs
            ]
        )

    @router.get(
        "/audits",
        response_model=OperationsAuditCollection,
        summary="List persisted audit records for manual operations",
    )
    async def list_audits(
        request: Request,
        environment: DeploymentEnvironment,
    ) -> OperationsAuditCollection:
        return _operations_service(request).list_audits(environment=environment)

    @router.post(
        "/reingest",
        response_model=OperationsReingestResponse,
        status_code=status.HTTP_202_ACCEPTED,
        summary="Reingest a document or source without overwriting historical jobs",
    )
    async def reingest(
        payload: OperationsReingestRequest,
        request: Request,
    ) -> OperationsReingestResponse:
        try:
            operation, jobs = _operations_service(request).reingest(
                requested_by=payload.requested_by,
                environment=payload.target_environment,
                confirmed_environment=payload.confirmed_environment,
                document_id=payload.document_id,
                source_id=payload.source_id,
                note=payload.note,
            )
        except (IngestionDocumentNotFoundError, IngestionSourceNotFoundError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except OperationsManualOperationBlockedError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return OperationsReingestResponse(
            environment_context=_operations_service(request).environment_context(payload.target_environment),
            operation=operation,
            jobs=jobs,
        )

    @router.post(
        "/indexes/rebuild",
        response_model=OperationsIndexRebuildResponse,
        summary="Rebuild retrieval indexes for a document version and keep an audit record",
    )
    async def rebuild_index(
        payload: OperationsIndexRebuildRequest,
        request: Request,
    ) -> OperationsIndexRebuildResponse:
        try:
            operation, index_status = _operations_service(request).rebuild_index(
                requested_by=payload.requested_by,
                environment=payload.target_environment,
                confirmed_environment=payload.confirmed_environment,
                document_version_id=payload.document_version_id,
                target_levels=payload.target_levels,
                note=payload.note,
            )
        except RetrievalIndexNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except OperationsManualOperationBlockedError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return OperationsIndexRebuildResponse(
            environment_context=_operations_service(request).environment_context(payload.target_environment),
            operation=operation,
            index_status=index_status,
        )

    @router.post(
        "/documents/{document_id}/offline",
        response_model=OperationsDocumentControlResponse,
        summary="Take a document offline while preserving its version history",
    )
    async def offline_document(
        document_id: str,
        payload: OperationsDocumentControlPayload,
        request: Request,
    ) -> OperationsDocumentControlResponse:
        try:
            operation, document = _operations_service(request).offline_document(
                requested_by=payload.requested_by,
                environment=payload.target_environment,
                confirmed_environment=payload.confirmed_environment,
                document_id=document_id,
                note=payload.note,
            )
        except IngestionDocumentNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except OperationsManualOperationBlockedError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return OperationsDocumentControlResponse(
            environment_context=_operations_service(request).environment_context(payload.target_environment),
            operation=operation,
            document=document,
        )

    @router.post(
        "/documents/{document_id}/rollback",
        response_model=OperationsDocumentControlResponse,
        summary="Rollback a document to a previous version without deleting history",
    )
    async def rollback_document(
        document_id: str,
        payload: OperationsDocumentRollbackPayload,
        request: Request,
    ) -> OperationsDocumentControlResponse:
        try:
            operation, document = _operations_service(request).rollback_document_version(
                requested_by=payload.requested_by,
                environment=payload.target_environment,
                confirmed_environment=payload.confirmed_environment,
                document_id=document_id,
                document_version_id=payload.target_document_version_id,
                note=payload.note,
            )
        except (IngestionDocumentNotFoundError, IngestionDocumentVersionNotFoundError) as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except OperationsManualOperationBlockedError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        return OperationsDocumentControlResponse(
            environment_context=_operations_service(request).environment_context(payload.target_environment),
            operation=operation,
            document=document,
        )

    return router
