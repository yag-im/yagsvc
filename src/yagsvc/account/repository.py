"""Repository encapsulating persistence operations for :class:`UserDAO`."""

from typing import Any

from sqlalchemy.orm import Session

from yagsvc.models.accounts import UserDAO


class UserRepository:
    """Data-access operations for user records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: int) -> UserDAO | None:
        """Return the user with the given id, or ``None`` if it does not exist."""
        return self._session.get(UserDAO, user_id)

    def update(self, user_id: int, values: dict[str, Any]) -> UserDAO | None:
        """Apply ``values`` to the user with ``user_id`` and flush.

        Returns the updated user, or ``None`` if no user exists with that id.
        Empty ``values`` is a no-op and returns the loaded user unchanged.
        """
        user = self._session.get(UserDAO, user_id)
        if user is None:
            return None
        for key, value in values.items():
            setattr(user, key, value)
        self._session.flush()
        return user
