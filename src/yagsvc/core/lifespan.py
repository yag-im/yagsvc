"""Application lifespan management for startup and graceful shutdown."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from yagsvc.core.config import Settings
from yagsvc.core.database import create_engine, create_session_factory

logger = logging.getLogger("yagsvc.lifespan")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Initialize shared resources on startup and dispose of them on shutdown."""
    settings: Settings = app.state.settings
    engine = create_engine(settings)
    app.state.db_engine = engine
    app.state.db_sessionmaker = create_session_factory(engine)
    logger.info("application_startup_complete", extra={"environment": settings.environment})
    try:
        yield
    finally:
        engine.dispose()
        logger.info("application_shutdown_complete")
