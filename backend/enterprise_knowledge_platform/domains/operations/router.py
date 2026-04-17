from __future__ import annotations

from fastapi import APIRouter, Request

from ...contracts import DomainCapability
from ...ingestion_models import IngestionJobStatus
from ...ingestion_orchestrator import IngestionOrchestrator
from ...operations_models import (
    OperationsCollectionInventory,
    OperationsCollectionInventoryItem,
    OperationsDocumentInventory,
    OperationsDocumentInventoryItem,
    OperationsFailedJobInventory,
    OperationsFailedJobInventoryItem,
    OperationsFailureRecoveryContext,
    OperationsIndexInventory,
    OperationsJobInventory,
)
from ...retrieval_index import RetrievalIndexStore
from ...settings import DeploymentEnvironment


def _ingestion_orchestrator(request: Request) -> IngestionOrchestrator:
    return request.app.state.ingestion_orchestrator


def _retrieval_index(request: Request) -> RetrievalIndexStore:
    return request.app.state.retrieval_index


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
        return OperationsCollectionInventory(collections=collections)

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
        return OperationsDocumentInventory(documents=documents)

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
        return OperationsFailedJobInventory(failed_jobs=failed_jobs)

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
            indexes=_retrieval_index(request).list_version_statuses(environment=environment)
        )

    return router
