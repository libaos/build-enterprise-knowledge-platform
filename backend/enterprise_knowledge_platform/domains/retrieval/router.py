from fastapi import APIRouter

from ...contracts import DomainCapability
from ...retrieval_contracts import RetrievalPipelineContract, build_retrieval_pipeline_contract
from ...retrieval_prefilter import RetrievalPrefilterRequest, RetrievalPrefilterResponse, apply_prefilters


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
        "/prefilter",
        response_model=RetrievalPrefilterResponse,
        summary="Apply metadata, time, environment, and permission prefilters before rerank",
    )
    async def prefilter_candidates(payload: RetrievalPrefilterRequest) -> RetrievalPrefilterResponse:
        return apply_prefilters(payload)

    return router
