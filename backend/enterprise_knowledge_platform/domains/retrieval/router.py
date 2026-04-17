from fastapi import APIRouter, HTTPException, Request, status

from ...contracts import DomainCapability
from ...retrieval_contracts import NormalizedQuery, RetrievalPipelineContract, build_retrieval_pipeline_contract
from ...retrieval_contracts import RetrievedCandidateCollection, RerankedCandidateCollection
from ...retrieval_index import (
    RetrievalIndexBuildRequest,
    RetrievalIndexNotFoundError,
    RetrievalIndexStore,
    RetrievalIndexVersionStatus,
    RetrievalRecallRequest,
)
from ...retrieval_normalization import RetrievalNormalizationRequest, normalize_query
from ...retrieval_prefilter import RetrievalPrefilterRequest, RetrievalPrefilterResponse, apply_prefilters
from ...retrieval_rerank import (
    RetrievalRerankProviderUnavailableError,
    RetrievalRerankRequest,
    RetrievalReranker,
)


def _retrieval_index(request: Request) -> RetrievalIndexStore:
    return request.app.state.retrieval_index


def _retrieval_reranker(request: Request) -> RetrievalReranker:
    return request.app.state.retrieval_reranker


def build_router() -> APIRouter:
    router = APIRouter(tags=["retrieval"])

    @router.get(
        "/capability",
        response_model=DomainCapability,
        summary="Retrieval capability placeholder",
    )
    async def get_capability() -> DomainCapability:
        return DomainCapability(
            domain="retrieval",
            summary="Unified retrieval capability entrypoint for staged query processing, filtered recall, fusion, and rerank contracts.",
        )

    @router.get(
        "/contracts/pipeline",
        response_model=RetrievalPipelineContract,
        summary="Describe the staged retrieval pipeline contract",
    )
    async def get_pipeline_contract() -> RetrievalPipelineContract:
        return build_retrieval_pipeline_contract()

    @router.post(
        "/normalize",
        response_model=NormalizedQuery,
        summary="Normalize retrieval queries and preserve a stage trace",
    )
    async def normalize_retrieval_query(payload: RetrievalNormalizationRequest) -> NormalizedQuery:
        return normalize_query(payload)

    @router.post(
        "/prefilter",
        response_model=RetrievalPrefilterResponse,
        summary="Apply metadata, time, environment, and permission prefilters before rerank",
    )
    async def prefilter_candidates(payload: RetrievalPrefilterRequest) -> RetrievalPrefilterResponse:
        return apply_prefilters(payload)

    @router.post(
        "/indexes/build",
        response_model=RetrievalIndexVersionStatus,
        status_code=status.HTTP_201_CREATED,
        summary="Build section, chunk, and document retrieval units for a document version",
    )
    async def build_retrieval_indexes(
        payload: RetrievalIndexBuildRequest,
        request: Request,
    ) -> RetrievalIndexVersionStatus:
        return _retrieval_index(request).build(payload)

    @router.get(
        "/indexes/{document_version_id}",
        response_model=RetrievalIndexVersionStatus,
        summary="Inspect indexed retrieval units for a document version",
    )
    async def get_retrieval_index_status(
        document_version_id: str,
        request: Request,
    ) -> RetrievalIndexVersionStatus:
        try:
            return _retrieval_index(request).get_version_status(document_version_id)
        except RetrievalIndexNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown indexed document version '{document_version_id}'.",
            ) from exc

    @router.post(
        "/recall",
        response_model=RetrievedCandidateCollection,
        summary="Recall indexed section, chunk, and document candidates for the current active version set",
    )
    async def recall_candidates(
        payload: RetrievalRecallRequest,
        request: Request,
    ) -> RetrievedCandidateCollection:
        return _retrieval_index(request).recall(payload)

    @router.post(
        "/rerank",
        response_model=RerankedCandidateCollection,
        summary="Apply provider-isolated strong rerank while preserving candidate sources and fallback safety",
    )
    async def rerank_candidates(
        payload: RetrievalRerankRequest,
        request: Request,
    ) -> RerankedCandidateCollection:
        try:
            return _retrieval_reranker(request).rerank(
                payload,
                content_lookup=_retrieval_index(request).candidate_content,
            )
        except RetrievalRerankProviderUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

    return router
