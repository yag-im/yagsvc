"""FastAPI dependency-injection providers shared by all domains.

These expose the request-scoped database session and the settings to the API through ``Depends``
without any global state.
"""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from yagsvc.core.config import Settings, get_settings


def get_db_session(request: Request) -> Iterator[Session]:
    """Yield a database session bound to the application's session factory.

    Commits on success so writes performed by the request handler are persisted.
    Rolls back if the handler raises, then re-raises the exception.
    """
    session_factory: sessionmaker[Session] = request.app.state.db_sessionmaker
    with session_factory() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        else:
            session.commit()


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(get_db_session)]
