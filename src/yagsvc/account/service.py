"""Business logic for user retrieval, lifecycle and OAuth sign-in workflows."""

import logging

from yagsvc.account.errors import UserNotFound
from yagsvc.account.repository import OAuthRepository, UserRepository
from yagsvc.account.schemas import OAuthSignIn, UserPatch, UserRead, UserUpdate
from yagsvc.models.accounts import OAuthDAO, UserDAO

log = logging.getLogger(__name__)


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


class OAuthService:
    """Coordinate sign-in through OAuth provider accounts."""

    def __init__(self, repository: OAuthRepository) -> None:
        self._repository = repository

    def sign_in(self, data: OAuthSignIn) -> UserRead:
        """Return the user bound to the provider account, creating the link and the user when missing.

        The provider token is only stored when the link is created. Inactive users are returned as is.
        """
        link = self._repository.get(data.provider, data.provider_user_id)
        if link is None:
            created = self._repository.create_with_user(
                data.provider, data.provider_user_id, data.token, UserDAO(email=data.email, name=data.name)
            )
            if created is not None:
                log.info("created user %s with %s oauth link %s", created.user_id, data.provider, created.id)
                return UserRead.model_validate(created.user)
            # a concurrent sign-in linked the account first
            link = self._require(self._repository.get(data.provider, data.provider_user_id), data)
            log.info("%s oauth link %s was concurrently created", data.provider, link.id)
        if link.user_id is None:
            # lock the link, so concurrent sign-ins bind it to a single user
            link = self._require(self._repository.get(data.provider, data.provider_user_id, for_update=True), data)
            if link.user_id is None:
                self._repository.bind_user(link, UserDAO(email=data.email, name=data.name))
                log.info("created user %s for unbound %s oauth link %s", link.user_id, data.provider, link.id)
        return UserRead.model_validate(link.user)

    @staticmethod
    def _require(link: OAuthDAO | None, data: OAuthSignIn) -> OAuthDAO:
        if link is None:
            # e.g. the provider_user_id is already linked to another provider's account (unique on its own)
            raise RuntimeError(f"{data.provider} oauth link of provider user {data.provider_user_id} is unavailable")
        return link
