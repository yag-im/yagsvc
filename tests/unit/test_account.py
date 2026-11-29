"""Unit tests for the account domain: user service with a stubbed repository, and the users API."""

import datetime as dt
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from yagsvc.account.errors import UserNotFound
from yagsvc.account.schemas import UserPatch, UserUpdate
from yagsvc.account.service import UserService
from yagsvc.models.accounts import UserDAO


class _StubUserRepository:
    def __init__(self, user: UserDAO | None) -> None:
        self._user = user
        self.requested_id: int | None = None
        self.updated_id: int | None = None
        self.applied_values: dict[str, Any] | None = None

    def get_by_id(self, user_id: int) -> UserDAO | None:
        self.requested_id = user_id
        return self._user

    def update(self, user_id: int, values: dict[str, Any]) -> UserDAO | None:
        self.updated_id = user_id
        self.applied_values = values
        if self._user is None:
            return None
        for key, value in values.items():
            setattr(self._user, key, value)
        return self._user


def _make_user() -> UserDAO:
    return UserDAO(
        id=42,
        email="grace@yag.dc",
        name="Grace Hopper",
        tz="UTC",
        apps_lib=None,
        dob=dt.date(1906, 12, 9),
        is_active=True,
    )


def test_get_user_returns_contract() -> None:
    repository = _StubUserRepository(_make_user())
    service = UserService(repository)  # type: ignore[arg-type]

    result = service.get_user(42)

    assert result.id == 42
    assert result.name == "Grace Hopper"
    assert repository.requested_id == 42


def test_get_user_missing_raises() -> None:
    service = UserService(_StubUserRepository(None))  # type: ignore[arg-type]

    with pytest.raises(UserNotFound):
        service.get_user(999)


def test_replace_user_applies_all_fields() -> None:
    repository = _StubUserRepository(_make_user())
    service = UserService(repository)  # type: ignore[arg-type]

    payload = UserUpdate(
        email="ada@yag.dc",
        name="Ada Lovelace",
        tz="Europe/London",
        apps_lib={"editor": "vscode"},
        dob=dt.date(1815, 12, 10),
        is_active=False,
    )
    result = service.replace_user(42, payload)

    assert repository.updated_id == 42
    assert repository.applied_values == {
        "email": "ada@yag.dc",
        "name": "Ada Lovelace",
        "tz": "Europe/London",
        "apps_lib": {"editor": "vscode"},
        "dob": dt.date(1815, 12, 10),
        "is_active": False,
    }
    assert result.name == "Ada Lovelace"
    assert result.is_active is False


def test_replace_user_missing_raises() -> None:
    service = UserService(_StubUserRepository(None))  # type: ignore[arg-type]

    payload = UserUpdate(
        email=None,
        name=None,
        tz="UTC",
        apps_lib=None,
        dob=dt.date(2000, 1, 1),
        is_active=True,
    )
    with pytest.raises(UserNotFound):
        service.replace_user(999, payload)


def test_patch_user_only_sets_provided_fields() -> None:
    repository = _StubUserRepository(_make_user())
    service = UserService(repository)  # type: ignore[arg-type]

    result = service.patch_user(42, UserPatch(name="Amazing Grace"))

    assert repository.applied_values == {"name": "Amazing Grace"}
    assert result.name == "Amazing Grace"
    # untouched fields remain their original values
    assert result.tz == "UTC"
    assert result.is_active is True


def test_patch_user_can_clear_nullable_field() -> None:
    repository = _StubUserRepository(_make_user())
    service = UserService(repository)  # type: ignore[arg-type]

    result = service.patch_user(42, UserPatch(email=None))

    assert repository.applied_values == {"email": None}
    assert result.email is None


def test_patch_user_empty_body_is_noop() -> None:
    repository = _StubUserRepository(_make_user())
    service = UserService(repository)  # type: ignore[arg-type]

    result = service.patch_user(42, UserPatch())

    assert repository.applied_values == {}
    assert result.name == "Grace Hopper"


def test_patch_user_missing_raises() -> None:
    service = UserService(_StubUserRepository(None))  # type: ignore[arg-type]

    with pytest.raises(UserNotFound):
        service.patch_user(999, UserPatch(name="Nobody"))


def test_get_unknown_user_returns_problem_json(client: TestClient, db: MagicMock) -> None:
    db.get.return_value = None

    response = client.get("/users/999")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "user-not-found",
        "title": "User not found",
        "status": 404,
        "detail": "User '999' was not found.",
        "instance": "/users/999",
        "user_id": 999,
    }


def test_patch_user_rejects_unknown_field(client: TestClient) -> None:
    response = client.patch("/users/1", json={"nickname": "Ada"})

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["errors"][0]["loc"] == ["body", "nickname"]
