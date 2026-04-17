from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ...contracts import DomainCapability
from ...document_models import DocumentVersionRecord
from ...ingestion_contracts import (
    IngestionStandardizationContract,
    build_ingestion_standardization_contract,
)
from ...ingestion_models import DeduplicationStatus, IngestionJobRecord, IngestionVersionPayload
from ...ingestion_orchestrator import (
    IngestionNotFoundError,
    IngestionOrchestrator,
    IngestionSourceNotFoundError,
    IngestionSourceRegistrationError,
    IngestionStateTransitionError,
)
from ...trace_store import TraceStore
from ...ingestion_models import (
    DirectorySourceRegistrationPayload,
    IncrementalSyncRequest,
    RegisteredSourceDetail,
    ScheduledSourceRegistrationPayload,
)


class IngestionJobResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job: IngestionJobRecord


class IngestionJobCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jobs: list[IngestionJobRecord]


class ActiveDocumentVersionCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    versions: list[DocumentVersionRecord]


class RegisteredSourceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: RegisteredSourceDetail


class RegisteredSourceCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sources: list[RegisteredSourceDetail]


class IncrementalSyncResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: RegisteredSourceDetail
    jobs: list[IngestionJobRecord]
    skipped_document_source_keys: list[str]


class IngestionFailurePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1)
    deduplication_status: DeduplicationStatus = DeduplicationStatus.NOT_CHECKED


class IngestionSuccessPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deduplication_status: DeduplicationStatus


class IngestionRetryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1)


def _orchestrator(request: Request) -> IngestionOrchestrator:
    return request.app.state.ingestion_orchestrator


def _trace_store(request: Request) -> TraceStore:
    return request.app.state.trace_store


def build_router() -> APIRouter:
    router = APIRouter(tags=["ingestion"])

    @router.get(
        "/capability",
        response_model=DomainCapability,
        summary="Ingestion capability placeholder",
    )
    async def get_capability() -> DomainCapability:
        return DomainCapability(
            domain="ingestion",
            summary="Unified ingestion capability entrypoint for source registration and job orchestration.",
        )

    @router.get(
        "/contracts/standardization",
        response_model=IngestionStandardizationContract,
        summary="Describe the supported ingestion source contract",
    )
    async def get_standardization_contract() -> IngestionStandardizationContract:
        return build_ingestion_standardization_contract()

    @router.post(
        "/jobs/manual-upload",
        response_model=IngestionJobResponse,
        status_code=status.HTTP_202_ACCEPTED,
        summary="Queue a manual-upload ingestion job",
    )
    async def queue_manual_upload(payload: IngestionVersionPayload, request: Request) -> IngestionJobResponse:
        try:
            job = _orchestrator(request).enqueue_manual_upload(payload)
        except IngestionStateTransitionError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        _trace_store(request).record_ingestion_event(
            trace_id=request.state.trace_id,
            job=job,
        )
        return IngestionJobResponse(job=job)

    @router.post(
        "/sources/directory-sync",
        response_model=RegisteredSourceResponse,
        status_code=status.HTTP_201_CREATED,
        summary="Register a directory-scanned ingestion source",
    )
    async def register_directory_source(
        payload: DirectorySourceRegistrationPayload,
        request: Request,
    ) -> RegisteredSourceResponse:
        try:
            source = _orchestrator(request).register_directory_source(payload)
        except IngestionSourceRegistrationError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return RegisteredSourceResponse(source=source)

    @router.post(
        "/sources/scheduled-sync",
        response_model=RegisteredSourceResponse,
        status_code=status.HTTP_201_CREATED,
        summary="Register a scheduled-sync ingestion source",
    )
    async def register_scheduled_source(
        payload: ScheduledSourceRegistrationPayload,
        request: Request,
    ) -> RegisteredSourceResponse:
        try:
            source = _orchestrator(request).register_scheduled_source(payload)
        except IngestionSourceRegistrationError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        return RegisteredSourceResponse(source=source)

    @router.get(
        "/sources",
        response_model=RegisteredSourceCollection,
        summary="List registered ingestion sources",
    )
    async def list_sources(request: Request) -> RegisteredSourceCollection:
        return RegisteredSourceCollection(sources=_orchestrator(request).list_sources())

    @router.post(
        "/sources/{source_id}/incremental-sync",
        response_model=IncrementalSyncResponse,
        status_code=status.HTTP_202_ACCEPTED,
        summary="Queue incremental updates for a registered ingestion source",
    )
    async def queue_incremental_sync(
        source_id: str,
        payload: IncrementalSyncRequest,
        request: Request,
    ) -> IncrementalSyncResponse:
        try:
            source, jobs, skipped_document_source_keys = _orchestrator(request).enqueue_incremental_sync(
                source_id,
                payload,
            )
        except IngestionSourceNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown ingestion source '{source_id}'.") from exc
        for job in jobs:
            _trace_store(request).record_ingestion_event(
                trace_id=request.state.trace_id,
                job=job,
            )
        return IncrementalSyncResponse(
            source=source,
            jobs=jobs,
            skipped_document_source_keys=skipped_document_source_keys,
        )

    @router.get(
        "/jobs",
        response_model=IngestionJobCollection,
        summary="List ingestion jobs",
    )
    async def list_jobs(request: Request) -> IngestionJobCollection:
        return IngestionJobCollection(jobs=_orchestrator(request).list_jobs())

    @router.get(
        "/versions/active",
        response_model=ActiveDocumentVersionCollection,
        summary="List document versions eligible for retrieval and answer",
    )
    async def list_active_versions(request: Request) -> ActiveDocumentVersionCollection:
        return ActiveDocumentVersionCollection(
            versions=_orchestrator(request).list_active_versions()
        )

    @router.get(
        "/jobs/{job_id}",
        response_model=IngestionJobResponse,
        summary="Fetch an ingestion job",
    )
    async def get_job(job_id: str, request: Request) -> IngestionJobResponse:
        try:
            job = _orchestrator(request).get_job(job_id)
        except IngestionNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown ingestion job '{job_id}'.") from exc
        return IngestionJobResponse(job=job)

    @router.post(
        "/jobs/{job_id}/start",
        response_model=IngestionJobResponse,
        summary="Move an ingestion job into running",
    )
    async def start_job(job_id: str, request: Request) -> IngestionJobResponse:
        try:
            job = _orchestrator(request).start_job(job_id)
        except IngestionNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown ingestion job '{job_id}'.") from exc
        except IngestionStateTransitionError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        _trace_store(request).record_ingestion_event(
            trace_id=request.state.trace_id,
            job=job,
        )
        return IngestionJobResponse(job=job)

    @router.post(
        "/jobs/{job_id}/fail",
        response_model=IngestionJobResponse,
        summary="Fail an ingestion job",
    )
    async def fail_job(job_id: str, payload: IngestionFailurePayload, request: Request) -> IngestionJobResponse:
        try:
            job = _orchestrator(request).fail_job(
                job_id,
                reason=payload.reason,
                deduplication_status=payload.deduplication_status,
            )
        except IngestionNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown ingestion job '{job_id}'.") from exc
        except IngestionStateTransitionError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        _trace_store(request).record_ingestion_event(
            trace_id=request.state.trace_id,
            job=job,
        )
        return IngestionJobResponse(job=job)

    @router.post(
        "/jobs/{job_id}/succeed",
        response_model=IngestionJobResponse,
        summary="Complete an ingestion job successfully",
    )
    async def succeed_job(job_id: str, payload: IngestionSuccessPayload, request: Request) -> IngestionJobResponse:
        try:
            job = _orchestrator(request).succeed_job(
                job_id,
                deduplication_status=payload.deduplication_status,
            )
        except IngestionNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown ingestion job '{job_id}'.") from exc
        except IngestionStateTransitionError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        _trace_store(request).record_ingestion_event(
            trace_id=request.state.trace_id,
            job=job,
        )
        return IngestionJobResponse(job=job)

    @router.post(
        "/jobs/{job_id}/retry",
        response_model=IngestionJobResponse,
        summary="Create a retried ingestion job record",
    )
    async def retry_job(job_id: str, payload: IngestionRetryPayload, request: Request) -> IngestionJobResponse:
        try:
            job = _orchestrator(request).retry_job(job_id, reason=payload.reason)
        except IngestionNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown ingestion job '{job_id}'.") from exc
        except IngestionStateTransitionError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        _trace_store(request).record_ingestion_event(
            trace_id=request.state.trace_id,
            job=job,
        )
        return IngestionJobResponse(job=job)

    return router
