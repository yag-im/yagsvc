"""RFC 9457 problem types shared across domains and helpers for raising them.

Errors are returned as problem details (``application/problem+json``) by fastapi-rfc9457, see
:mod:`yagsvc.api.errors`. Each domain declares its own problem types in ``<domain>/errors.py``;
problem ``type`` identifiers are set explicitly, so renaming a class does not change the identifier
clients rely on, and must be unique across the whole service.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import ClassVar

from fastapi_rfc9457 import Problem

log = logging.getLogger("yagsvc.errors")


class YagProblem(Problem, abstract=True):
    """Base problem which fills in detail from a template using the problem's extension members."""

    detail_template: ClassVar[str | None] = None

    def __post_init__(self) -> None:
        if self.detail is None and self.detail_template:
            self.detail = self.detail_template.format(**{f: getattr(self, f) for f in self.__dataclass_fields__})


class AppReleaseNotFound(YagProblem):
    """No (visible) app release matches the given identifier."""

    type = "app-release-not-found"
    title = "App release not found"
    status = 404
    detail_template = "App release not found: {app_release_uuid}"
    app_release_uuid: str
    igdb_slug: str | None = None


class MissingSetting(YagProblem):
    """A setting required by the requested feature is not configured."""

    type = "missing-setting"
    title = "Service is misconfigured"
    status = 500
    detail_template = "Required setting is not configured: {setting}"
    setting: str


def require_setting[T](value: T | None, env_var: str) -> T:
    """Return a lazily-validated optional setting or raise :class:`MissingSetting`."""
    if value is None:
        log.error("required setting %s is not configured", env_var)
        raise MissingSetting(setting=env_var)
    return value


@contextmanager
def upstream_errors(problem: type[Problem], *exc_types: type[Exception]) -> Iterator[None]:
    """Converts given exceptions raised by an external service client into given problem."""
    try:
        yield
    except exc_types as e:
        log.exception(problem.title)
        raise problem() from e
