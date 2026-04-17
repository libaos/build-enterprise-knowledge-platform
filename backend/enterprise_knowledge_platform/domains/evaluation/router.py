from fastapi import APIRouter

from ...contracts import DomainCapability
from ...phase_one_acceptance import (
    PhaseOneAcceptanceContract,
    build_phase_one_acceptance_contract,
)
from ...phase_one_seed_data import PhaseOneSeedBundle, build_phase_one_seed_bundle


def build_router():
    router = APIRouter(tags=["evaluation"])

    @router.get(
        "/capability",
        response_model=DomainCapability,
        summary="Evaluation capability placeholder",
    )
    async def get_capability() -> DomainCapability:
        return DomainCapability(
            domain="evaluation",
            summary="Unified evaluation capability entrypoint for quality history, bad-case workflows, and acceptance gating.",
        )

    @router.get(
        "/acceptance/phase-one",
        response_model=PhaseOneAcceptanceContract,
        summary="Describe the versioned phase-one acceptance contract",
    )
    async def get_phase_one_acceptance_contract() -> PhaseOneAcceptanceContract:
        return build_phase_one_acceptance_contract()

    @router.get(
        "/seeds/phase-one",
        response_model=PhaseOneSeedBundle,
        summary="Describe the phase-one representative seed corpus and question set",
    )
    async def get_phase_one_seed_bundle() -> PhaseOneSeedBundle:
        return build_phase_one_seed_bundle()

    return router
