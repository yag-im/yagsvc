"""Unit tests for the port domain (ex-portsvc): upsert/publish API and RFC 9457 problem handling."""

import dataclasses
import logging
from unittest.mock import MagicMock

import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastapi_rfc9457 import Problem
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import Insert

from yagsvc.api import errors
from yagsvc.api.errors import register_exception_handlers
from yagsvc.errors import AppReleaseNotFound, upstream_errors
from yagsvc.models.games import AppCompanyDAO, AppDAO, AppPlatformDAO, AppReleaseDAO
from yagsvc.port.errors import (
    CompanyNotFound,
    IgdbFailed,
    InconsistentData,
    S3Failed,
    UaLockPointerUnknown,
)
from yagsvc.port.schemas import UpsertAppReleaseRequestDTO
from yagsvc.port.service import get_ua_lock_pointer_state, upsert_app_release

UPSERT_URL = "/ports/apps/foo/releases/bar"
PUBLISH_URL = "/ports/apps/foo/releases/bar/publish"
PROBLEM_JSON = "application/problem+json"


@pytest.fixture(autouse=True)
def _no_publish(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("yagsvc.port.api.publish", lambda *_: None)


def _extensions(problem: Problem) -> dict[str, object]:
    return {
        f.name: getattr(problem, f.name) for f in dataclasses.fields(problem) if f.name not in {"detail", "instance"}
    }


class TestApi:
    def test_malformed_yaml_returns_400(self, client: TestClient) -> None:
        res = client.post(UPSERT_URL, content="descr: [\n")
        assert res.status_code == 400
        assert res.headers["content-type"] == PROBLEM_JSON
        body = res.json()
        assert body["type"] == "malformed-body"
        assert body["instance"] == UPSERT_URL
        assert body["error"]

    def test_invalid_payload_returns_422(self, client: TestClient) -> None:
        res = client.post(UPSERT_URL, content="descr: {}\n")
        assert res.status_code == 422
        assert res.headers["content-type"] == PROBLEM_JSON
        body = res.json()
        assert body["type"] == "validation"
        with pytest.raises(ValidationError) as exc_info:
            UpsertAppReleaseRequestDTO.model_validate({"descr": {}})
        assert body["errors"] == [
            {"loc": list(e["loc"]), "detail": e["msg"], "type": e["type"]} for e in exc_info.value.errors()
        ]

    def test_publish_returns_204(self, client: TestClient) -> None:
        res = client.post(PUBLISH_URL)
        assert res.status_code == 204
        assert res.content == b""

    @pytest.mark.parametrize(
        "problem",
        [
            AppReleaseNotFound(igdb_slug="foo", app_release_uuid="bar"),
            CompanyNotFound(publisher="Acme"),
            InconsistentData(igdb_slug="foo"),
            S3Failed(),
        ],
    )
    def test_problem_is_returned(self, client: TestClient, monkeypatch: pytest.MonkeyPatch, problem: Problem) -> None:
        def fake_publish(*_: object) -> None:
            raise problem

        monkeypatch.setattr("yagsvc.port.api.publish", fake_publish)
        res = client.post(PUBLISH_URL)
        assert res.status_code == problem.status
        assert res.headers["content-type"] == PROBLEM_JSON
        expected = {"type": problem.type, "title": problem.title, "status": problem.status, "instance": PUBLISH_URL}
        if problem.detail:
            expected["detail"] = problem.detail
        assert res.json() == expected | _extensions(problem)

    def test_unknown_error_returns_500_without_details(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fake_publish(*_: object) -> None:
            raise RuntimeError("db password is secret")

        monkeypatch.setattr("yagsvc.port.api.publish", fake_publish)
        res = client.post(PUBLISH_URL)
        assert res.status_code == 500
        assert res.headers["content-type"] == PROBLEM_JSON
        assert "secret" not in res.text
        assert res.json()["title"] == "Internal Server Error"

    def test_error_responses_are_logged(self, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
        logged: list[str] = []
        monkeypatch.setattr(errors.log, "error", lambda msg, *_: logged.append(msg))
        res = client.post(UPSERT_URL, content="descr: {}\n")
        assert logged == [res.text]

    def test_unknown_error_is_not_logged_again_by_server(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        raised = RuntimeError("boom")

        def fake_publish(*_: object) -> None:
            raise raised

        monkeypatch.setattr("yagsvc.port.api.publish", fake_publish)
        client.post(PUBLISH_URL)

        def server_log_record(exc: Exception) -> logging.LogRecord:
            return logging.LogRecord(
                "uvicorn.error",
                logging.ERROR,
                __file__,
                0,
                "Exception in ASGI application",
                None,
                (type(exc), exc, None),
            )

        server_log = logging.getLogger("uvicorn.error")
        assert not server_log.filter(server_log_record(raised))
        assert server_log.filter(server_log_record(RuntimeError("not handled by app")))

    def test_openapi_documents_responses(self, client: TestClient) -> None:
        schema = client.get("/openapi.json").json()
        expected = {
            "upsert_port": (
                "/ports/apps/{igdb_slug}/releases/{app_release_uuid}",
                {"200", "400", "404", "422", "500", "502"},
            ),
            "publish_port": (
                "/ports/apps/{igdb_slug}/releases/{app_release_uuid}/publish",
                {"204", "404", "422", "500", "502"},
            ),
        }
        for op_id, (path, codes) in expected.items():
            op = schema["paths"][path]["post"]
            assert op["operationId"] == op_id
            assert op["summary"]
            assert set(op["responses"]) == codes
            for code, r in op["responses"].items():
                assert r["description"]
                if int(code) >= 400:
                    assert list(r["content"]) == [PROBLEM_JSON]
        upsert_422 = schema["paths"][expected["upsert_port"][0]]["post"]["responses"]["422"]
        assert {"ValidationProblem", "CompanyNotFound", "PlatformNotFound", "UaLockPointerUnknown"} <= set(
            upsert_422["content"][PROBLEM_JSON]["examples"]
        )
        assert "HTTPValidationError" not in schema["components"]["schemas"]

    def test_openapi_problem_schemas_match_responses(self, client: TestClient) -> None:
        schema = client.get("/openapi.json").json()
        components = schema["components"]["schemas"]
        for name in ("CompanyNotFound", "ValidationProblem", "InternalServerError", "ProblemDetail"):
            assert {"type", "title", "status"} <= set(components[name]["required"]), name
        assert set(components["CompanyNotFound"]["required"]) == {"type", "title", "status", "publisher"}
        invalid_param = components["InvalidParam"]
        assert "input" not in invalid_param["properties"]
        assert invalid_param["description"] == "One field-level validation failure."
        upsert_422 = schema["paths"]["/ports/apps/{igdb_slug}/releases/{app_release_uuid}"]["post"]["responses"]["422"]
        validation_example = upsert_422["content"][PROBLEM_JSON]["examples"]["ValidationProblem"]["value"]
        assert validation_example["errors"] == [{"loc": ["string"], "detail": "string", "type": "string"}]


class TestErrors:
    def test_request_validation_error_returns_problem(self) -> None:
        app = FastAPI()
        register_exception_handlers(app)

        @app.get("/items/{item_id}")
        def get_item(item_id: int) -> int:
            return item_id

        res = TestClient(app).get("/items/foo")
        assert res.status_code == 422
        assert res.headers["content-type"] == PROBLEM_JSON
        body = res.json()
        assert body["type"] == "validation"
        assert body["instance"] == "/items/foo"
        assert body["errors"] == [
            {
                "loc": ["path", "item_id"],
                "detail": "Input should be a valid integer, unable to parse string as an integer",
                "type": "int_parsing",
            }
        ]

    def test_upstream_errors_converts_client_errors(self) -> None:
        with pytest.raises(IgdbFailed), upstream_errors(IgdbFailed, requests.RequestException):
            raise requests.ConnectionError

    def test_upstream_errors_passes_other_errors(self) -> None:
        with pytest.raises(KeyError), upstream_errors(IgdbFailed, requests.RequestException):
            raise KeyError

    def test_unknown_ua_lock_pointer_state_is_unprocessable(self) -> None:
        req = _upsert_request(runner="unknown")
        with pytest.raises(UaLockPointerUnknown) as exc_info:
            get_ua_lock_pointer_state(req)
        assert exc_info.value.runner == "unknown"


def _upsert_request(runner: str = "dosbox") -> UpsertAppReleaseRequestDTO:
    return UpsertAppReleaseRequestDTO.model_validate(
        {
            "descr": {
                "distro": {"format": "zip", "url": "u"},
                "igdb_slug": "foo",
                "lang": "en",
                "name": "Foo",
                "platform": "dos",
                "publisher": "Acme",
                "refs": {},
                "reqs": {"screen_width": 640, "screen_height": 480},
                "runner": {"name": runner, "ver": "1"},
                "uuid": "bar",
                "year_released": 1990,
            },
            "installer": {},
        }
    )


def _release_session(releases_updated: int) -> MagicMock:
    session = MagicMock()
    queries = {model: MagicMock() for model in (AppDAO, AppCompanyDAO, AppPlatformDAO, AppReleaseDAO)}
    queries[AppDAO].filter.return_value.update.return_value = 1
    queries[AppReleaseDAO].filter.return_value.update.return_value = releases_updated
    session.query.side_effect = queries.__getitem__
    return session


class TestUpsertAppRelease:
    def test_existing_release_is_updated_without_insert(self) -> None:
        # an INSERT ... ON CONFLICT would draw (and waste) a sequence id even for existing releases
        session = _release_session(releases_updated=1)

        upsert_app_release(session, "foo", "bar", _upsert_request())

        session.execute.assert_not_called()
        session.commit.assert_called_once()

    def test_missing_release_is_inserted(self) -> None:
        session = _release_session(releases_updated=0)

        upsert_app_release(session, "foo", "bar", _upsert_request())

        (stmt,), _ = session.execute.call_args
        assert isinstance(stmt, Insert)
        assert stmt.table.fullname == "games.releases"
        assert "ON CONFLICT" in str(stmt.compile(dialect=postgresql.dialect()))
        session.commit.assert_called_once()
