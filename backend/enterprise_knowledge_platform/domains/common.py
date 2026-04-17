from fastapi import APIRouter

from ..contracts import DomainCapability


def build_domain_router(*, domain: str, summary: str) -> APIRouter:
    router = APIRouter(tags=[domain])

    @router.get(
        "/capability",
        response_model=DomainCapability,
        summary=f"{domain.title()} capability placeholder",
    )
    async def get_capability() -> DomainCapability:
        return DomainCapability(domain=domain, summary=summary)

    return router
