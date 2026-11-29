"""RFC 9457 problem types raised by the session domain."""

from yagsvc.errors import YagProblem


class SessionNotFound(YagProblem):
    """No session exists with the given identifier."""

    type = "session-not-found"
    title = "Session not found"
    status = 404
    detail_template = "Session not found: {session_id}"
    session_id: str


class SessionConflict(YagProblem):
    """The requested operation conflicts with the current session state."""

    type = "session-conflict"
    title = "Session state conflict"
    status = 409


class SessionsQuotaExceeded(YagProblem):
    """The user already has the maximum allowed number of sessions."""

    type = "sessions-quota-exceeded"
    title = "Sessions quota limit exceeded"
    status = 429
    detail_template = "Sessions quota limit exceeded for user: {user_id}"
    user_id: int
