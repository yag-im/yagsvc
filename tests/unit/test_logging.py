"""Unit tests for the structured JSON log formatter."""

import json
import logging

from yagsvc.core.config import Settings
from yagsvc.core.logging import ConsoleFormatter, JsonFormatter, configure_logging

_REQUIRED_FIELDS = (
    "timestamp",
    "severity",
    "service",
    "environment",
    "request_id",
    "trace_id",
    "span_id",
    "message",
)


def _make_record() -> logging.LogRecord:
    return logging.LogRecord(
        name="yagsvc.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="hello %s",
        args=("world",),
        exc_info=None,
    )


def test_formatter_emits_required_fields() -> None:
    formatter = JsonFormatter(service="yagsvc", environment="test")

    payload = json.loads(formatter.format(_make_record()))

    for field in _REQUIRED_FIELDS:
        assert field in payload
    assert payload["message"] == "hello world"
    assert payload["severity"] == "INFO"
    assert payload["service"] == "yagsvc"
    assert payload["environment"] == "test"


def test_formatter_includes_extra_attributes() -> None:
    formatter = JsonFormatter(service="yagsvc", environment="test")
    record = _make_record()
    record.http_status = 200

    payload = json.loads(formatter.format(record))

    assert payload["http_status"] == 200


def test_console_formatter_renders_message_level_and_extras() -> None:
    record = _make_record()
    record.http_status = 200

    line = ConsoleFormatter().format(record)

    assert "\033[" in line
    assert "INFO" in line
    assert "yagsvc.test" in line
    assert "hello world" in line
    assert "http_status=" in line
    assert "200" in line


def test_formatters_drop_uvicorn_color_message() -> None:
    record = _make_record()
    record.color_message = "\033[36mhello\033[0m %s"

    assert "color_message" not in json.loads(JsonFormatter(service="yagsvc", environment="test").format(record))
    assert "color_message" not in ConsoleFormatter().format(record)


def test_server_access_log_is_disabled() -> None:
    # requests are access-logged once, by the request middleware (yagsvc.access)
    configure_logging(Settings(_env_file=None))  # pyright: ignore[reportCallIssue]

    server_access = logging.getLogger("uvicorn.access")
    assert not server_access.handlers
    assert not server_access.propagate


def test_access_log_is_warning_level_regardless_of_service_log_level() -> None:
    configure_logging(Settings(_env_file=None, log_level="DEBUG"))  # pyright: ignore[reportCallIssue]

    access_log = logging.getLogger("yagsvc.access")
    assert not access_log.isEnabledFor(logging.INFO)
    assert access_log.isEnabledFor(logging.WARNING)
    assert logging.getLogger("yagsvc").isEnabledFor(logging.DEBUG)


def test_sqlalchemy_engine_logger_ignores_info_in_debug_mode() -> None:
    configure_logging(Settings(_env_file=None, debug=True))  # pyright: ignore[reportCallIssue]

    engine_log = logging.getLogger("sqlalchemy.engine.Engine")
    assert not engine_log.isEnabledFor(logging.INFO)
    assert engine_log.isEnabledFor(logging.WARNING)
