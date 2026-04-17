from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from ...contracts import DomainCapability
from ...document_models import DocumentVersionRecord
from ...ingestion_models import DeduplicationStatus, IngestionJobRecord, IngestionVersionPayload
from ...ingestion_orchestrator import (
    IngestionNotFoundError,
    IngestionOrchestrator,
    IngestionStateTransitionError,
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
        return IngestionJobResponse(job=job)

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
        return IngestionJobResponse(job=job)

    return router
