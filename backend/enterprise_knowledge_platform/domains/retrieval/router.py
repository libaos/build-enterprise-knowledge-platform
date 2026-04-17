from fastapi import APIRouter

from ...contracts import DomainCapability
from ...retrieval_contracts import RetrievalPipelineContract, build_retrieval_pipeline_contract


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

    return router
