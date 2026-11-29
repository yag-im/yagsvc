"""Unit tests for application configuration."""

import pytest
from pydantic import ValidationError

from tests.conftest import TEST_ENV
from yagsvc.core.config import Settings


def _settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # pyright: ignore[reportCallIssue]


def test_missing_db_password_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_DB_PASSWORD")
    with pytest.raises(ValidationError):
        _settings()


def test_empty_env_value_counts_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_DB_PASSWORD", "")
    with pytest.raises(ValidationError):
        _settings()
    monkeypatch.setenv("APP_DB_PASSWORD", "p")
    monkeypatch.setenv("APP_IGDB_CLIENT_ID", "")
    assert _settings().igdb_client_id is None


def test_settings_use_app_prefix_and_parse_json() -> None:
    settings = _settings()
    assert settings.db_user == "yag"
    assert settings.data_centers == ["us-west-1", "us-east-1", "eu-central-1"]
    assert settings.runners_conf["dosbox"]["ver"] == "0.74"
    assert settings.signaler_host == TEST_ENV["APP_SIGNALER_HOST"]


def test_log_level_is_normalized() -> None:
    assert _settings(log_level="debug").log_level == "DEBUG"


def test_invalid_log_level_rejected() -> None:
    with pytest.raises(ValidationError):
        _settings(log_level="verbose")


def test_log_format_defaults_to_console_locally_and_json_elsewhere() -> None:
    assert _settings(environment="local").log_format == "console"
    assert _settings(environment="prod").log_format == "json"
    assert _settings(environment="local", log_format="json").log_format == "json"


def test_sqldb_engine_options_parsed_from_json_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_SQLDB_ENGINE_OPTIONS", '{"pool_pre_ping": true, "pool_size": 2, "pool_timeout": 10}')
    assert _settings().sqldb_engine_options == {"pool_pre_ping": True, "pool_size": 2, "pool_timeout": 10}


def test_sqldb_engine_options_defaults_to_empty() -> None:
    assert _settings().sqldb_engine_options == {}


def test_sqldb_engine_options_rejects_non_object(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_SQLDB_ENGINE_OPTIONS", "[1, 2]")
    with pytest.raises(ValidationError):
        _settings()


def test_sqlalchemy_dsn_escapes_password() -> None:
    settings = _settings(db_password="p@ss/word")
    assert settings.sqlalchemy_dsn == "postgresql+psycopg://yag:p%40ss%2Fword@localhost:5432/yag"
    assert "p@ss/word" not in repr(settings)
