"""Fixtures for unit tests: isolated settings and an app wired to a mocked database session."""

from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from yagsvc.api.dependencies import get_db_session
from yagsvc.main import create_app


@pytest.fixture(autouse=True)
def _isolated_settings(test_env: None) -> None:
    """Every unit test runs with the minimal test settings (see tests/conftest.py)."""


@pytest.fixture
def db() -> MagicMock:
    """A stand-in for the request-scoped SQLAlchemy session."""
    return MagicMock(name="db")


@pytest.fixture
def client(db: MagicMock) -> Iterator[TestClient]:
    app = create_app()

    def _override_get_db_session() -> Iterator[MagicMock]:
        yield db

    app.dependency_overrides[get_db_session] = _override_get_db_session
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
