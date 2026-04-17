from ..common import build_domain_router


def build_router():
    return build_domain_router(
        domain="operations",
        summary="Unified operations capability entrypoint for future inventory, trace, and control APIs.",
    )
