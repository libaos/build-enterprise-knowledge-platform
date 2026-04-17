from ..common import build_domain_router


def build_router():
    return build_domain_router(
        domain="ingestion",
        summary="Unified ingestion capability entrypoint for future source registration and job orchestration.",
    )
