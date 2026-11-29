"""RFC 9457 problem types raised by the account domain."""

from yagsvc.errors import YagProblem


class UserNotFound(YagProblem):
    """No user exists with the given identifier."""

    type = "user-not-found"
    title = "User not found"
    status = 404
    detail_template = "User '{user_id}' was not found."
    user_id: int
