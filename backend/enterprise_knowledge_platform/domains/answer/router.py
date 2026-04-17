from ..common import build_domain_router


def build_router():
    return build_domain_router(
        domain="answer",
        summary="Unified answer capability entrypoint for future evidence-aware response generation.",
    )
