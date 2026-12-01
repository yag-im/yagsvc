"""Integration tests for the account users API."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from yagsvc.account.repository import OAuthRepository
from yagsvc.models.accounts import OAuthDAO, UserDAO


def test_get_user_returns_name(client: TestClient, seeded_user: UserDAO) -> None:
    response = client.get(f"/users/{seeded_user.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == seeded_user.id
    assert body["name"] == "Ada Lovelace"
    assert response.headers["x-request-id"]


def test_get_unknown_user_returns_problem_json(client: TestClient) -> None:
    response = client.get("/users/999999999")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 404
    assert body["title"] == "User not found"


def test_get_user_invalid_id_returns_422(client: TestClient) -> None:
    response = client.get("/users/not-a-valid-id")

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 422
    assert "errors" in body


def test_put_user_replaces_all_fields(client: TestClient, seeded_user: UserDAO) -> None:
    payload = {
        "email": "ada+new@yag.dc",
        "name": "Augusta Ada King",
        "tz": "Europe/London",
        "apps_lib": {"editor": "vscode"},
        "dob": "1815-12-10",
        "is_active": False,
    }
    response = client.put(f"/users/{seeded_user.id}", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == seeded_user.id
    assert body["email"] == "ada+new@yag.dc"
    assert body["name"] == "Augusta Ada King"
    assert body["tz"] == "Europe/London"
    assert body["apps_lib"] == {"editor": "vscode"}
    assert body["dob"] == "1815-12-10"
    assert body["is_active"] is False

    # Follow-up read reflects the persisted state.
    read = client.get(f"/users/{seeded_user.id}")
    assert read.status_code == 200
    assert read.json() == body


def test_put_unknown_user_returns_404(client: TestClient) -> None:
    payload = {
        "email": None,
        "name": None,
        "tz": "UTC",
        "apps_lib": None,
        "dob": "2000-01-01",
        "is_active": True,
    }
    response = client.put("/users/999999999", json=payload)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_put_missing_required_field_returns_422(client: TestClient, seeded_user: UserDAO) -> None:
    # 'tz' omitted → validation error (PUT requires every mutable field).
    payload = {
        "email": None,
        "name": None,
        "apps_lib": None,
        "dob": "2000-01-01",
        "is_active": True,
    }
    response = client.put(f"/users/{seeded_user.id}", json=payload)

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")


def test_patch_user_updates_only_provided_field(client: TestClient, seeded_user: UserDAO) -> None:
    response = client.patch(f"/users/{seeded_user.id}", json={"name": "Ada, Countess of Lovelace"})

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Ada, Countess of Lovelace"
    assert body["email"] == "ada@yag.dc"  # unchanged


def test_patch_user_can_clear_nullable_field(client: TestClient, seeded_user: UserDAO) -> None:
    response = client.patch(f"/users/{seeded_user.id}", json={"email": None})

    assert response.status_code == 200
    assert response.json()["email"] is None


def test_patch_user_rejects_unknown_field(client: TestClient, seeded_user: UserDAO) -> None:
    response = client.patch(f"/users/{seeded_user.id}", json={"nickname": "Ada"})

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")


def test_patch_unknown_user_returns_404(client: TestClient) -> None:
    response = client.patch("/users/999999999", json={"name": "Ghost"})

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def _sign_in_payload(link: OAuthDAO | None = None) -> dict:
    return {
        "provider": link.provider if link else "google",
        "provider_user_id": link.provider_user_id if link else f"test-{uuid.uuid4()}",
        "token": {"access_token": "new", "expires_in": 3600},
        "email": "grace@yag.dc",
        "name": "Grace Hopper",
    }


def _links(db_session: Session, provider_user_id: str) -> list[OAuthDAO]:
    return list(db_session.scalars(select(OAuthDAO).filter_by(provider_user_id=provider_user_id)))


def _users_count(db_session: Session) -> int:
    return db_session.scalar(select(func.count()).select_from(UserDAO)) or 0


def test_oauth_sign_in_new_account_creates_link_and_user(client: TestClient, db_session: Session) -> None:
    payload = _sign_in_payload()

    response = client.post("/users/oauth/sign_in", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "grace@yag.dc"
    assert body["name"] == "Grace Hopper"
    assert body["tz"] == "UTC"
    assert body["is_active"] is True
    [link] = _links(db_session, payload["provider_user_id"])
    assert link.provider == "google"
    assert link.user_id == body["id"]
    assert link.token == payload["token"]
    assert link.created_at.tzinfo is None


def test_oauth_sign_in_existing_link_returns_its_user(
    client: TestClient, db_session: Session, seeded_oauth_link: OAuthDAO
) -> None:
    users_before = _users_count(db_session)

    response = client.post("/users/oauth/sign_in", json=_sign_in_payload(seeded_oauth_link))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == seeded_oauth_link.user_id
    assert body["name"] == "Ada Lovelace"  # existing user is not overwritten
    assert _users_count(db_session) == users_before
    assert seeded_oauth_link.provider_user_id
    [link] = _links(db_session, seeded_oauth_link.provider_user_id)
    assert link.token == {"access_token": "old"}  # only stored when the link is created


def test_oauth_sign_in_unbound_link_binds_new_user(
    client: TestClient, db_session: Session, unbound_oauth_link: OAuthDAO
) -> None:
    response = client.post("/users/oauth/sign_in", json=_sign_in_payload(unbound_oauth_link))

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Grace Hopper"
    db_session.refresh(unbound_oauth_link)
    assert unbound_oauth_link.user_id == body["id"]


def test_oauth_sign_in_returns_inactive_user(
    client: TestClient, db_session: Session, seeded_oauth_link: OAuthDAO, seeded_user: UserDAO
) -> None:
    seeded_user.is_active = False
    db_session.flush()

    response = client.post("/users/oauth/sign_in", json=_sign_in_payload(seeded_oauth_link))

    assert response.status_code == 200
    assert response.json()["id"] == seeded_user.id
    assert response.json()["is_active"] is False


def test_oauth_sign_in_concurrently_linked_account_returns_its_user(
    client: TestClient, db_session: Session, seeded_oauth_link: OAuthDAO, monkeypatch: pytest.MonkeyPatch
) -> None:
    # the first lookup misses the link, as if it was committed by a concurrent sign-in right after
    original_get = OAuthRepository.get
    calls = 0

    def stale_get(self: OAuthRepository, *args, **kwargs) -> OAuthDAO | None:
        nonlocal calls
        calls += 1
        return None if calls == 1 else original_get(self, *args, **kwargs)

    monkeypatch.setattr(OAuthRepository, "get", stale_get)
    users_before = _users_count(db_session)

    response = client.post("/users/oauth/sign_in", json=_sign_in_payload(seeded_oauth_link))

    assert response.status_code == 200
    assert response.json()["id"] == seeded_oauth_link.user_id
    assert _users_count(db_session) == users_before  # the user of the failed link insert is rolled back
    assert seeded_oauth_link.provider_user_id
    assert len(_links(db_session, seeded_oauth_link.provider_user_id)) == 1


def test_oauth_sign_in_missing_required_field_returns_422(client: TestClient, db_session: Session) -> None:
    payload = _sign_in_payload()
    del payload["token"]

    response = client.post("/users/oauth/sign_in", json=payload)

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert _links(db_session, payload["provider_user_id"]) == []
