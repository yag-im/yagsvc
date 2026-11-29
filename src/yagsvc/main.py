"""FastAPI application factory."""

from fastapi import FastAPI

from yagsvc import __version__
from yagsvc.api import health
from yagsvc.api.errors import register_exception_handlers
from yagsvc.api.middleware import RequestContextMiddleware
from yagsvc.api.router import api_router
from yagsvc.core.config import get_settings
from yagsvc.core.lifespan import lifespan
from yagsvc.core.logging import configure_logging


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Settings come from :func:`yagsvc.core.config.get_settings`, the single source of configuration
    shared with the domain layer.
    """
    settings = get_settings()
    configure_logging(settings)

    app = FastAPI(
        title="yagsvc",
        version=__version__,
        summary="yag platform service: accounts, ports, apps, sessions and jukebox cluster management.",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    app.state.settings = settings

    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(api_router)

    return app
