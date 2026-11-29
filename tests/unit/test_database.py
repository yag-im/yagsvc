"""Unit tests for database engine construction."""

from typing import Any

from sqlalchemy.pool import QueuePool

from yagsvc.core.config import Settings
from yagsvc.core.database import create_engine


def _pool(settings: Settings) -> Any:
    pool = create_engine(settings).pool
    assert isinstance(pool, QueuePool)
    return pool


def test_engine_uses_db_settings_by_default() -> None:
    settings = Settings(_env_file=None, db_pool_size=7, db_max_overflow=4)  # pyright: ignore[reportCallIssue]
    pool = _pool(settings)
    assert pool.size() == 7
    assert pool._max_overflow == 4
    assert pool._pre_ping is True


def test_engine_options_override_db_settings() -> None:
    options = {"pool_pre_ping": True, "pool_size": 2, "max_overflow": 3, "pool_timeout": 10, "pool_recycle": 120}
    settings = Settings(_env_file=None, sqldb_engine_options=options)  # pyright: ignore[reportCallIssue]
    pool = _pool(settings)
    assert pool.size() == 2
    assert pool._max_overflow == 3
    assert pool._timeout == 10
    assert pool._recycle == 120
