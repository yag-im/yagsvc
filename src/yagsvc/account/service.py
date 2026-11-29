"""Business logic for user retrieval and lifecycle workflows."""

from yagsvc.account.errors import UserNotFound
from yagsvc.account.repository import UserRepository
from yagsvc.account.schemas import UserPatch, UserRead, UserUpdate


class UserService:
    """Coordinate user-related business operations."""

    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    def get_user(self, user_id: int) -> UserRead:
        """Return the user identified by ``user_id``.

        Raises:
            UserNotFound: If no user exists with the given id.
        """
        user = self._repository.get_by_id(user_id)
        if user is None:
            raise UserNotFound(user_id=user_id)
        return UserRead.model_validate(user)

    def replace_user(self, user_id: int, data: UserUpdate) -> UserRead:
        """Replace every mutable field of ``user_id`` with the payload values.

        Raises:
            UserNotFound: If no user exists with the given id.
        """
        user = self._repository.update(user_id, data.model_dump())
        if user is None:
            raise UserNotFound(user_id=user_id)
        return UserRead.model_validate(user)

    def patch_user(self, user_id: int, data: UserPatch) -> UserRead:
        """Apply only the fields explicitly present in ``data``.

        Raises:
            UserNotFound: If no user exists with the given id.
        """
        changes = data.model_dump(exclude_unset=True)
        user = self._repository.update(user_id, changes)
        if user is None:
            raise UserNotFound(user_id=user_id)
        return UserRead.model_validate(user)
