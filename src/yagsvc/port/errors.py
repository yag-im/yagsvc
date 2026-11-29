"""RFC 9457 problem types raised by the port domain."""

from yagsvc.errors import YagProblem


class MalformedBody(YagProblem):
    """Request body is not a valid YAML."""

    type = "malformed-body"
    title = "Malformed request body"
    status = 400
    detail_template = "Request body is not a valid YAML, see error for parser message"
    error: str


class AppNotFound(YagProblem):
    """App with given IGDB slug exists neither in DB nor on IGDB."""

    type = "app-not-found"
    title = "App not found"
    status = 404
    detail_template = "App not found: {igdb_slug}"
    igdb_slug: str


class CompanyNotFound(YagProblem):
    """Publisher from descriptor is not in DB."""

    type = "company-not-found"
    title = "Company not found"
    status = 422
    detail_template = "Company not found: {publisher}"
    publisher: str


class PlatformNotFound(YagProblem):
    """Platform from descriptor is not in DB."""

    type = "platform-not-found"
    title = "Platform not found"
    status = 422
    detail_template = "Platform not found: {platform}"
    platform: str


class UaLockPointerUnknown(YagProblem):
    """UA lock pointer state is not set and cannot be derived from runner/installer."""

    type = "ua-lock-pointer-unknown"
    title = "UA lock pointer state cannot be determined"
    status = 422
    detail_template = (
        "Cannot determine UA lock pointer state for runner: {runner}, set descr.reqs.ua.lock_pointer explicitly"
    )
    runner: str


class InconsistentData(YagProblem):
    """IGDB slug matches more than one app in DB."""

    type = "inconsistent-data"
    title = "Inconsistent app data"
    status = 500
    detail_template = "Multiple apps match IGDB slug: {igdb_slug}, please investigate"
    igdb_slug: str


class IgdbFailed(YagProblem):
    """IGDB is unreachable, returned an error or rejected credentials."""

    type = "igdb-failed"
    title = "IGDB request failed"
    status = 502


class S3Failed(YagProblem):
    """S3 is unreachable or rejected the upload."""

    type = "s3-failed"
    title = "S3 request failed"
    status = 502
