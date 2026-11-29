"""Centralized logging configuration.

Outside ``local``, log records are emitted as single-line JSON objects enriched with service
metadata, the active request id and the active OpenTelemetry trace/span ids. Locally they are
colored human-readable lines (``APP_LOG_FORMAT`` overrides either default).
Access logs come from the request middleware only (uvicorn's are disabled).
"""

import datetime as dt
import json
import logging
import logging.config
from typing import Any

from yagsvc.core.config import Settings
from yagsvc.core.context import request_id_ctx
from yagsvc.core.observability import current_trace_context

_TALKATIVE_LOGGERS = {
    "botocore": "INFO",
    "docker": "INFO",
    "fabric": "INFO",
    "invoke": "INFO",
    "keystoneauth": "INFO",
    "paramiko": "WARNING",
    "stevedore": "INFO",
    "urllib3": "INFO",
}

_RESERVED_RECORD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        # uvicorn's ANSI-colored duplicate of the message
        "color_message",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    }
)


class JsonFormatter(logging.Formatter):
    """Render log records as structured JSON with correlation metadata."""

    def __init__(self, service: str, environment: str) -> None:
        super().__init__()
        self._service = service
        self._environment = environment

    def format(self, record: logging.LogRecord) -> str:
        trace_id, span_id = current_trace_context()
        payload: dict[str, Any] = {
            "timestamp": dt.datetime.fromtimestamp(record.created, tz=dt.UTC).isoformat(),
            "severity": record.levelname,
            "service": self._service,
            "environment": self._environment,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_ctx.get(),
            "trace_id": trace_id,
            "span_id": span_id,
        }

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)

        for key, value in record.__dict__.items():
            if key not in _RESERVED_RECORD_ATTRS and key not in payload:
                payload[key] = value

        return json.dumps(payload, default=str, separators=(",", ":"))


_RESET = "\033[0m"
_DIM = "\033[2m"
_CYAN = "\033[36m"
_MAGENTA = "\033[35m"
_LEVEL_COLORS = {
    "DEBUG": "\033[34m",
    "INFO": "\033[32m",
    "WARNING": "\033[33m",
    "ERROR": "\033[31m",
    "CRITICAL": "\033[1;41m",
}


class ConsoleFormatter(logging.Formatter):
    """Render log records as colored human-readable lines (local development)."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = dt.datetime.fromtimestamp(record.created).astimezone().strftime("%H:%M:%S.%f")[:-3]
        level_color = _LEVEL_COLORS.get(record.levelname, "")
        parts = [
            f"{_DIM}{timestamp}{_RESET}",
            f"{level_color}{record.levelname:<8}{_RESET}",
            f"{_CYAN}{record.name}{_RESET}",
        ]
        request_id = request_id_ctx.get()
        if request_id:
            parts.append(f"{_MAGENTA}[{request_id[:8]}]{_RESET}")
        parts.append(record.getMessage())

        extras = [
            f"{_DIM}{key}={_RESET}{value}"
            for key, value in record.__dict__.items()
            if key not in _RESERVED_RECORD_ATTRS
        ]
        line = " ".join(parts + extras)

        if record.exc_info:
            line += f"\n{_LEVEL_COLORS['ERROR']}{self.formatException(record.exc_info)}{_RESET}"
        if record.stack_info:
            line += f"\n{self.formatStack(record.stack_info)}"
        return line


def build_logging_config(settings: Settings) -> dict[str, Any]:
    """Build a :func:`logging.config.dictConfig` dictionary for the service."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "json": {
                "()": JsonFormatter,
                "service": settings.service_name,
                "environment": settings.environment,
            },
            "console": {"()": ConsoleFormatter},
        },
        "handlers": {
            "stdout": {
                "class": "logging.StreamHandler",
                "formatter": settings.log_format,
                "stream": "ext://sys.stdout",
            },
        },
        "loggers": {
            "yagsvc": {"handlers": ["stdout"], "level": settings.log_level, "propagate": False},
            "uvicorn": {"handlers": ["stdout"], "level": settings.log_level, "propagate": False},
            "uvicorn.error": {"handlers": ["stdout"], "level": settings.log_level, "propagate": False},
            # access logs are emitted by yagsvc.api.middleware.RequestContextMiddleware (without health probes);
            # the app factory re-applies this config, which would otherwise re-enable uvicorn's duplicate ones
            "uvicorn.access": {"handlers": [], "propagate": False},
            # per-request access records are INFO, so they are muted; propagates to the "yagsvc" handlers
            "yagsvc.access": {"level": "WARNING"},
            "sqlalchemy.engine": {
                "handlers": ["stdout"],
                "level": "INFO" if settings.debug else "WARNING",
                "propagate": False,
            },
            "sqlalchemy.engine.Engine": {"level": "WARNING"},
            # talkative third-party modules
            **{name: {"level": level} for name, level in _TALKATIVE_LOGGERS.items()},
        },
        "root": {"handlers": ["stdout"], "level": settings.log_level},
    }


def configure_logging(settings: Settings) -> None:
    """Apply the structured logging configuration to the root logging system."""
    logging.config.dictConfig(build_logging_config(settings))
