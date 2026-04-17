from ..common import build_domain_router


def build_router():
    return build_domain_router(
        domain="retrieval",
        summary="Unified retrieval capability entrypoint for future query processing and recall pipelines.",
    )
