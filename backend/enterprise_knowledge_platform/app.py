from __future__ import annotations

from fastapi import FastAPI

from .answer_service import RuleBasedAnswerComposer
from .domain_registry import enabled_modules
from .evaluation_store import EvaluationStore
from .error_handling import register_exception_handlers
from .ingestion_orchestrator import IngestionOrchestrator
from .operations_service import OperationsService
from .retrieval_index import RetrievalIndexStore
from .retrieval_rerank import RetrievalReranker
from .settings import AppSettings
from .trace_store import TraceStore
from .tracing import register_trace_middleware


def create_app(settings: AppSettings | None = None) -> FastAPI:
    app_settings = settings or AppSettings.from_env()
    app = FastAPI(
        title=app_settings.title,
        version=app_settings.version,
        description="FastAPI modular monolith skeleton for the enterprise knowledge platform.",
    )
    app.state.settings = app_settings
    app.state.ingestion_orchestrator = IngestionOrchestrator()
    app.state.retrieval_index = RetrievalIndexStore()
    app.state.retrieval_reranker = RetrievalReranker()
    app.state.answer_composer = RuleBasedAnswerComposer()
    app.state.evaluation_store = EvaluationStore()
    app.state.trace_store = TraceStore()
    app.state.operations_service = OperationsService(
        app_settings=app_settings,
        ingestion_orchestrator=app.state.ingestion_orchestrator,
        retrieval_index=app.state.retrieval_index,
    )
    register_trace_middleware(app)
    register_exception_handlers(app)

    @app.get("/healthz", tags=["platform"], summary="Health check")
    async def healthz() -> dict[str, object]:
        return {
            "status": "ok",
            "environment": app_settings.environment.value,
            "config_source": app_settings.config_source,
            "storage_target": app_settings.targets.storage_namespace,
            "index_target": app_settings.targets.index_namespace,
            "enabled_domains": list(app_settings.ordered_enabled_domains),
        }

    for module in enabled_modules(app_settings):
        app.include_router(module.router_factory(), prefix=f"{app_settings.api_prefix}{module.prefix}")

    return app
