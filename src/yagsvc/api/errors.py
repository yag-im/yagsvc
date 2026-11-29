"""Centralized exception handling producing RFC 9457 ``application/problem+json`` responses.

Problems (see :mod:`yagsvc.errors`), request validation errors and unhandled exceptions are rendered
by fastapi-rfc9457 and logged. Framework errors (e.g. unknown route 404, 405) keep FastAPI's default
format.
"""

import inspect
import logging
from collections.abc import Awaitable, Callable
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi_rfc9457 import Problem
from fastapi_rfc9457.server import add_problem_handlers
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

log = logging.getLogger("yagsvc.errors")

Handler = Callable[[Request, Any], Response | Awaitable[Response]]

_LOGGED_ATTR = "_yagsvc_logged"
_ALWAYS_SENT_MEMBERS = ("type", "title", "status")


class _SkipLoggedErrors(logging.Filter):
    """Drops server's duplicate traceback of an error already logged by our handler.

    Starlette re-raises unhandled errors after the handler responds, so uvicorn logs them again.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        exc = record.exc_info[1] if record.exc_info else None
        return not getattr(exc, _LOGGED_ATTR, False)


_skip_logged_errors = _SkipLoggedErrors()


def _logged(handler: Handler, *, with_traceback: bool = False) -> Handler:
    """Wraps library's handler to log every problem response it produces."""

    async def wrapper(request: Request, e: Exception) -> Response:
        if with_traceback:
            log.exception(e)
            setattr(e, _LOGGED_ATTR, True)
        res = handler(request, e)
        if inspect.isawaitable(res):
            res = await res
        log.error(bytes(res.body).decode())
        return res

    return wrapper


def _fix_openapi(schema: dict[str, Any]) -> None:
    """Aligns library-generated problem schemas with what is actually sent."""
    components = schema.get("components", {}).get("schemas", {})
    for component in components.values():
        if set(_ALWAYS_SENT_MEMBERS) <= component.get("properties", {}).keys():
            component["required"] = list(dict.fromkeys([*_ALWAYS_SENT_MEMBERS, *component.get("required", [])]))
    # strip_debug=True never sends offending input of validation errors
    if invalid_param := components.get("InvalidParam"):
        invalid_param.get("properties", {}).pop("input", None)
        invalid_param["description"] = "One field-level validation failure."
    for path_item in schema.get("paths", {}).values():
        for op in path_item.values():
            for res in op.get("responses", {}).values():
                for media in res.get("content", {}).values():
                    for example in media.get("examples", {}).values():
                        for error in example.get("value", {}).get("errors", []):
                            error.pop("input", None)


def register_exception_handlers(app: FastAPI) -> None:
    """Register all problem+json exception handlers on the application."""
    add_problem_handlers(app, strip_debug=True)
    for exc_type in (Problem, RequestValidationError):
        app.add_exception_handler(exc_type, _logged(app.exception_handlers[exc_type]))
    app.add_exception_handler(Exception, _logged(app.exception_handlers[Exception], with_traceback=True))
    logging.getLogger("uvicorn.error").addFilter(_skip_logged_errors)

    # framework errors (e.g. unknown route 404, 405) keep FastAPI's default format
    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, e: StarletteHTTPException) -> Response:
        return await http_exception_handler(request, e)

    gen_openapi = app.openapi  # library's wrapper, builds problem responses and components

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            _fix_openapi(gen_openapi())
        return cast(dict[str, Any], app.openapi_schema)

    app.openapi = openapi  # type: ignore[method-assign]
