from ..common import build_domain_router


def build_router():
    return build_domain_router(
        domain="evaluation",
        summary="Unified evaluation capability entrypoint for future quality and bad-case workflows.",
    )
