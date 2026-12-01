"""Repositories encapsulating persistence operations for :class:`UserDAO` and :class:`OAuthDAO`."""

import datetime as dt
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from yagsvc.models.accounts import OAUTH_PROVIDER_USER_ID_KEY, OAuthDAO, UserDAO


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


class OAuthRepository:
    """Data-access operations for OAuth provider account links."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, provider: str, provider_user_id: str, *, for_update: bool = False) -> OAuthDAO | None:
        """Return the link of the ``provider``/``provider_user_id`` account, or ``None`` if it does not exist.

        ``for_update`` row-locks the link until the end of the transaction and reloads its current state.
        """
        stmt = select(OAuthDAO).filter_by(provider=provider, provider_user_id=provider_user_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return self._session.scalars(stmt).one_or_none()

    def create_with_user(
        self, provider: str, provider_user_id: str, token: dict[str, Any], user: UserDAO
    ) -> OAuthDAO | None:
        """Insert a link of the ``provider``/``provider_user_id`` account bound to the new ``user`` and flush.

        Returns ``None``, inserting nothing, if the account is already linked (e.g. by a concurrent sign-in).
        """
        link = OAuthDAO(
            provider=provider,
            provider_user_id=provider_user_id,
            token=token,
            created_at=dt.datetime.now(dt.UTC).replace(tzinfo=None),
            user=user,
        )
        try:
            # savepoint: a unique violation must not abort the request's transaction
            with self._session.begin_nested():
                self._session.add(link)
        except IntegrityError as e:
            if getattr(getattr(e.orig, "diag", None), "constraint_name", None) != OAUTH_PROVIDER_USER_ID_KEY:
                raise
            return None
        return link

    def bind_user(self, link: OAuthDAO, user: UserDAO) -> None:
        """Bind ``link`` to the new ``user`` and flush."""
        link.user = user
        self._session.flush()
