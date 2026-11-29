"""Shared pytest fixtures.

Unit tests never read the developer's ``.env``/``secrets.env``: settings come from the minimal
environment below. Integration-only fixtures (which require a running database and the dotenv
files) live in ``tests/integration/conftest.py``.
"""

import os
from collections.abc import Iterator

import pytest

from yagsvc.core.config import Settings, get_settings

TEST_ENV = {
    "APP_DB_HOST": "localhost",
    "APP_DB_PASSWORD": "test",
    "APP_DATA_CENTERS": '["us-west-1", "us-east-1", "eu-central-1"]',
    "APP_RUNNERS_CONF": '{"dosbox": {"ver": "0.74", "window_system": "x11", "gpu": null}}',
    "APP_SIGNALER_HOST": "yag.test",
    "APP_SIGNALER_URI": "ws://signaler.yag.test/webrtc/streamd",
    "APP_STUN_URI": "stun://stun.yag.test:3478",
    "APP_JUKEBOX_DOCKER_REPO_PREFIX": "docker.io/library",
}


@pytest.fixture
def test_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate settings from the developer's environment and dotenv files."""
    for name in list(os.environ):
        if name.startswith("APP_"):
            monkeypatch.delenv(name)
    for name, value in TEST_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark tests by suite directory, so ``-m unit`` / ``-m integration`` select them."""
    for item in items:
        for suite in ("unit", "integration"):
            if f"tests/{suite}/" in item.path.as_posix():
                item.add_marker(suite)
