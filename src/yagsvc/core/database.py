"""Database engine and session factory construction.

A single synchronous engine (one connection pool, one database user) serves every domain. Request
handlers are sync and run in the threadpool because the domain logic is blocking (docker, fabric,
boto3, openstack, requests).
"""

from typing import Any

from sqlalchemy import Engine
from sqlalchemy import create_engine as sa_create_engine
from sqlalchemy.orm import Session, sessionmaker

from yagsvc.core.config import Settings


def create_engine(settings: Settings) -> Engine:
    """Create the SQLAlchemy engine with pooling and query timeouts.

    ``settings.sqldb_engine_options`` is applied on top of the defaults derived from the
    ``db_*`` settings, so any engine keyword argument can be overridden from configuration.
    """
    statement_timeout_ms = str(int(settings.db_command_timeout_seconds * 1000))
    engine_kwargs: dict[str, Any] = {
        "pool_size": settings.db_pool_size,
        "max_overflow": settings.db_max_overflow,
        "pool_timeout": settings.db_pool_timeout_seconds,
        "pool_recycle": settings.db_pool_recycle_seconds,
        "pool_pre_ping": True,
        "echo": False,
        "connect_args": {
            "application_name": settings.service_name,
            "connect_timeout": int(settings.db_pool_timeout_seconds),
            # libpq has no client-side query timeout; enforce it server-side.
            "options": f"-c statement_timeout={statement_timeout_ms}",
        },
    }
    engine_kwargs.update(settings.sqldb_engine_options)
    return sa_create_engine(settings.sqlalchemy_dsn, **engine_kwargs)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to the given engine."""
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
