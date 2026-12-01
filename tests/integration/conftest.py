"""Fixtures for integration tests.

Integration tests run against the yag database on sqldb.yag.dc with the single yag user, configured
through ``.env``/``secrets.env``. The schema is expected to already exist; tests only add and remove data.
Each test executes inside a transaction that is rolled back on teardown to guarantee isolation (commits
issued by the domain layer only release savepoints).
"""

import datetime as dt
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Connection, Engine
from sqlalchemy.orm import Session

from yagsvc.api.dependencies import get_db_session
from yagsvc.core.config import Settings, get_settings
from yagsvc.core.database import create_engine
from yagsvc.main import create_app
from yagsvc.models.accounts import OAuthDAO, UserDAO


@pytest.fixture(scope="session")
def settings() -> Settings:
    get_settings.cache_clear()
    try:
        return get_settings()
    except ValidationError as e:
        pytest.skip(f"Integration tests require a complete .env/secrets.env configuration: {e}")


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Iterator[Engine]:
    engine = create_engine(settings)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_connection(engine: Engine) -> Iterator[Connection]:
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            if transaction.is_active:
                transaction.rollback()


@pytest.fixture
def db_session(db_connection: Connection) -> Iterator[Session]:
    session = Session(bind=db_connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(settings: Settings, db_session: Session) -> Iterator[TestClient]:
    app = create_app()

    def _override_get_db_session() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db_session] = _override_get_db_session
    with TestClient(app) as http_client:
        yield http_client


@pytest.fixture
def seeded_user(db_session: Session) -> UserDAO:
    user = UserDAO(email="ada@yag.dc", name="Ada Lovelace")
    db_session.add(user)
    db_session.flush()
    return user


def _add_oauth_link(db_session: Session, user: UserDAO | None) -> OAuthDAO:
    link = OAuthDAO(
        provider="discord",
        provider_user_id=f"test-{uuid.uuid4()}",
        token={"access_token": "old"},
        created_at=dt.datetime(2020, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None),
        user=user,
    )
    db_session.add(link)
    db_session.flush()
    return link


@pytest.fixture
def seeded_oauth_link(db_session: Session, seeded_user: UserDAO) -> OAuthDAO:
    return _add_oauth_link(db_session, seeded_user)


@pytest.fixture
def unbound_oauth_link(db_session: Session) -> OAuthDAO:
    return _add_oauth_link(db_session, None)
