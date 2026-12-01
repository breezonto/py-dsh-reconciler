"""FastAPI application factory.

The service is assembled here: configuration → provider registry → HTTP
routers (W3C v0.2 + extended REST) → middleware (CORS) → error handlers.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .api.rest import router as rest_router
from .api.w3c import router as w3c_router
from .config import Settings, load_settings
from .providers import ProviderRegistry, build_registry

_DESCRIPTION = (
    "Extensible entity reconciliation service.\n\n"
    "Exposes the W3C Reconciliation Service API v0.2 (OpenRefine-compatible) at "
    "``/reconcile/{provider_id}`` and an agent-friendly REST API at ``/api/v1``. "
    "Supports federated reconciliation (routing to external services such as "
    "Wikidata) and native reconciliation (local datasets / data APIs such as TMDB)."
)


def create_app(
    settings: Settings | None = None,
    registry: ProviderRegistry | None = None,
) -> FastAPI:
    """Create the FastAPI application.

    ``settings`` and ``registry`` are optional for testing; when neither is
    supplied, settings are loaded from the configured file.  A supplied
    ``registry`` is used directly instead of being built from settings.
    """
    if settings is None and registry is None:
        settings = load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if registry is not None:
            app.state.registry = registry
        else:
            app.state.registry = await build_registry(settings)
        yield
        await app.state.registry.close()

    app = FastAPI(
        title="Reconciliation Service",
        version=__version__,
        description=_DESCRIPTION,
        lifespan=lifespan,
    )
    app.state.settings = settings

    # CORS is mandatory for W3C v0.2 conformance.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(RuntimeError)
    async def runtime_error_handler(request: Request, exc: RuntimeError) -> JSONResponse:
        return JSONResponse(
            status_code=502, content={"error": "bad_gateway", "detail": str(exc)}
        )

    @app.exception_handler(httpx.HTTPError)
    async def upstream_error_handler(request: Request, exc: httpx.HTTPError) -> JSONResponse:
        return JSONResponse(
            status_code=502, content={"error": "upstream_error", "detail": str(exc)}
        )

    app.include_router(w3c_router)
    app.include_router(rest_router)

    @app.get("/", tags=["service"], include_in_schema=False)
    async def index(request: Request) -> dict:
        providers = [
            {
                "id": p.id,
                "name": p.name,
                "mechanism": p.mechanism,
                "w3c_endpoint": f"/reconcile/{p.id}",
                "rest_base": f"/api/v1/providers/{p.id}",
            }
            for p in request.app.state.registry.list()
        ]
        return {
            "service": app.title,
            "version": __version__,
            "docs": "/docs",
            "openapi": "/openapi.json",
            "providers": providers,
        }

    return app
