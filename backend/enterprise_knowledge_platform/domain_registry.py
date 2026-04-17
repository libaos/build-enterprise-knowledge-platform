from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from fastapi import APIRouter

from .domains.answer.router import build_router as build_answer_router
from .domains.evaluation.router import build_router as build_evaluation_router
from .domains.ingestion.router import build_router as build_ingestion_router
from .domains.operations.router import build_router as build_operations_router
from .domains.retrieval.router import build_router as build_retrieval_router
from .settings import AppSettings


@dataclass(frozen=True, slots=True)
class DomainModule:
    name: str
    prefix: str
    router_factory: Callable[[], APIRouter]


DOMAIN_MODULES = (
    DomainModule(name="ingestion", prefix="/ingestion", router_factory=build_ingestion_router),
    DomainModule(name="retrieval", prefix="/retrieval", router_factory=build_retrieval_router),
    DomainModule(name="answer", prefix="/answer", router_factory=build_answer_router),
    DomainModule(name="operations", prefix="/operations", router_factory=build_operations_router),
    DomainModule(name="evaluation", prefix="/evaluation", router_factory=build_evaluation_router),
)


def enabled_modules(settings: AppSettings) -> tuple[DomainModule, ...]:
    return tuple(module for module in DOMAIN_MODULES if module.name in settings.effective_enabled_domains)
