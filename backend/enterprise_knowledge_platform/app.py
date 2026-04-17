from __future__ import annotations

from fastapi import FastAPI

from .domain_registry import enabled_modules
from .error_handling import register_exception_handlers
from .settings import AppSettings
from .tracing import register_trace_middleware


def create_app(settings: AppSettings | None = None) -> FastAPI:
    app_settings = settings or AppSettings()
    app = FastAPI(
        title=app_settings.title,
        version=app_settings.version,
        description="FastAPI modular monolith skeleton for the enterprise knowledge platform.",
    )
    register_trace_middleware(app)
    register_exception_handlers(app)

    @app.get("/healthz", tags=["platform"], summary="Health check")
    async def healthz() -> dict[str, object]:
        return {
            "status": "ok",
            "enabled_domains": list(app_settings.ordered_enabled_domains),
        }

    for module in enabled_modules(app_settings):
        app.include_router(module.router_factory(), prefix=f"{app_settings.api_prefix}{module.prefix}")

    return app
