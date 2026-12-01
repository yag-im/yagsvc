"""Unit tests for the session domain (ex-sessionsvc): sessions lifecycle and in-process calls to the app domain."""

import datetime as dt
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from yagsvc.app.schemas import RunAppResponseDTO
from yagsvc.jukebox.errors import ClusterOutOfResources, DockerApiFailed
from yagsvc.jukebox.schemas.container import DcRegion
from yagsvc.models.sessions import SessionDAO
from yagsvc.session import service
from yagsvc.session.repository import UpdateSessionDC
from yagsvc.session.schemas import CreateSessionRequestDTO, SessionDC, SessionStatus

CREATE_REQ = {"app_release_uuid": "r1", "user_id": 7, "ws_conn": {"id": "w2", "consumer_id": "p2"}}
CONTAINER = {"id": "c1", "node_id": "n1", "region": "US_EAST_1", "cpuset_cpus": [3]}


def _session_dao(**overrides: object) -> SessionDAO:
    values = {
        "id": "s1",
        "app_release_uuid": "r1",
        "container": CONTAINER,
        "status": "paused",
        "updated": dt.datetime(2026, 1, 1, 12, 0),  # noqa: DTZ001 - TIMESTAMP column without time zone
        "user_id": 7,
        "ws_conn": {"id": "w1", "consumer_id": "p1", "producer_id": "pr1"},
    }
    return SessionDAO(**(values | overrides))


@pytest.fixture
def repository(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    repo = MagicMock()
    for name in ("get_user_sessions", "get_session", "update_session", "create_session", "delete_session"):
        monkeypatch.setattr(service.repository, name, getattr(repo, name))
    return repo


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    app = MagicMock()
    monkeypatch.setattr(service, "app", app)
    return app


class TestSchemas:
    def test_container_region_is_stored_and_published_by_name(self):
        session = SessionDC.from_sessiondao(_session_dao())

        assert session.container is not None
        assert session.container.region is DcRegion.US_EAST_1
        assert session.updated.tzinfo is dt.UTC
        dumped = session.model_dump(mode="json")
        assert dumped["container"]["region"] == "US_EAST_1"
        assert dumped["updated"] == "2026-01-01T12:00:00+00:00"


class TestService:
    def test_create_session_runs_app(self, repository: MagicMock, app: MagicMock):
        repository.get_user_sessions.return_value = []
        repository.create_session.return_value = "s2"
        repository.update_session.return_value = None
        app.run_app.return_value = RunAppResponseDTO.model_validate(
            {"container": {"id": "c2", "node_id": "n2", "region": "us-west-1", "cpuset_cpus": [1]}}
        )
        db = MagicMock()

        res = service.create_session(db, CreateSessionRequestDTO.model_validate(CREATE_REQ))

        assert res.session_id == "s2"
        assert app.run_app.call_args.args[1].ws_conn.model_dump() == {"id": "w2", "consumer_id": "p2"}
        update: UpdateSessionDC = repository.update_session.call_args.args[1]
        assert update.container is not None
        assert update.container.model_dump(mode="json")["region"] == "US_WEST_1"

    def test_create_session_resumes_paused_session(self, repository: MagicMock, app: MagicMock):
        repository.get_user_sessions.return_value = [SessionDC.from_sessiondao(_session_dao())]
        repository.update_session.return_value = None
        db = MagicMock()

        res = service.create_session(db, CreateSessionRequestDTO.model_validate(CREATE_REQ))

        assert res.session_id == "s1"
        app.run_app.assert_not_called()
        resume_req = app.resume_app.call_args.args[1]
        assert resume_req.container.model_dump() == {"id": "c1", "node_id": "n1"}
        assert resume_req.ws_conn.model_dump() == {"id": "w2", "consumer_id": "p2"}
        update: UpdateSessionDC = repository.update_session.call_args.args[1]
        assert update.status == SessionStatus.PENDING
        assert update.ws_conn is not None and update.ws_conn.producer_id is None

    def test_create_session_reruns_container_on_core_conflict(self, repository: MagicMock, app: MagicMock):
        repository.get_user_sessions.return_value = []
        repository.create_session.return_value = "s2"
        repository.update_session.side_effect = [IntegrityError("upd", {}, Exception("dup core")), None]
        app.run_app.side_effect = [
            RunAppResponseDTO.model_validate(
                {"container": {"id": c, "node_id": "n2", "region": "us-west-1", "cpuset_cpus": [core]}}
            )
            for c, core in (("c1", 1), ("c2", 2))
        ]
        db = MagicMock()

        res = service.create_session(db, CreateSessionRequestDTO.model_validate(CREATE_REQ))

        assert res.session_id == "s2"
        db.rollback.assert_called_once()
        assert app.stop_app.call_args.args[1].container.model_dump() == {"id": "c1", "node_id": "n2"}
        update: UpdateSessionDC = repository.update_session.call_args.args[1]
        assert update.container is not None and update.container.id == "c2"

    def test_create_session_gives_up_after_repeated_core_conflicts(self, repository: MagicMock, app: MagicMock):
        repository.get_user_sessions.return_value = []
        repository.create_session.return_value = "s2"
        repository.update_session.side_effect = IntegrityError("upd", {}, Exception("dup core"))
        app.run_app.return_value = RunAppResponseDTO.model_validate(
            {"container": {"id": "c1", "node_id": "n2", "region": "us-west-1", "cpuset_cpus": [1]}}
        )
        app.stop_app.side_effect = DockerApiFailed(detail="node is down")

        with pytest.raises(ClusterOutOfResources):
            service.create_session(MagicMock(), CreateSessionRequestDTO.model_validate(CREATE_REQ))

        assert app.run_app.call_count == service.MAX_CPU_CORE_ALLOCATION_ATTEMPTS
        assert app.stop_app.call_count == service.MAX_CPU_CORE_ALLOCATION_ATTEMPTS

    def test_close_session_survives_stop_failure(self, repository: MagicMock, app: MagicMock):
        repository.get_session.return_value = SessionDC.from_sessiondao(_session_dao(status="active"))
        repository.delete_session.return_value = None
        app.stop_app.side_effect = DockerApiFailed(detail="node is down")

        service.close_session(MagicMock(), "s1")

        repository.delete_session.assert_called_once()


class TestApi:
    def test_create_session_conflicts_with_active_session(self, client: TestClient, db: MagicMock, app: MagicMock):
        db.query.return_value.filter.return_value.all.return_value = [_session_dao(status="active")]

        res = client.post("/sessions/create", json=CREATE_REQ)

        assert res.status_code == 409
        assert res.headers["content-type"] == "application/problem+json"
        assert res.json()["type"] == "session-conflict"
        app.run_app.assert_not_called()

    def test_create_session_quota_exceeded(self, client: TestClient, db: MagicMock, app: MagicMock):
        db.query.return_value.filter.return_value.all.return_value = [_session_dao(app_release_uuid="other")]

        res = client.post("/sessions/create", json=CREATE_REQ)

        assert res.status_code == 429
        assert res.json() == {
            "type": "sessions-quota-exceeded",
            "title": "Sessions quota limit exceeded",
            "status": 429,
            "detail": "Sessions quota limit exceeded for user: 7",
            "instance": "/sessions/create",
            "user_id": 7,
        }

    def test_get_unknown_session(self, client: TestClient, db: MagicMock):
        db.query.return_value.filter.return_value.first.return_value = None

        res = client.get("/sessions/s404")

        assert res.status_code == 404
        assert res.json()["session_id"] == "s404"

    def test_get_session_publishes_region_by_name(self, client: TestClient, db: MagicMock):
        db.query.return_value.filter.return_value.first.return_value = _session_dao()

        res = client.get("/sessions/s1")

        assert res.status_code == 200
        assert res.json()["session"]["container"]["region"] == "US_EAST_1"
