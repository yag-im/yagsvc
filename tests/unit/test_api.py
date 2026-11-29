"""Unit tests for the service-wide HTTP layer: routing, health probes, problem details and OpenAPI."""

import dataclasses
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import yagsvc.account.errors
import yagsvc.jukebox.errors
import yagsvc.port.errors
import yagsvc.session.errors
from yagsvc.errors import YagProblem

PROBLEM_JSON = "application/problem+json"

# one route per domain: path served -> path not served
ROUTES = {
    "/users/{user_id}": "/account/users/{user_id}",
    "/apps/run": "/app/apps/run",
    "/jukebox/cluster/status": "/cluster/status",
    "/ports/apps/{igdb_slug}/releases/{app_release_uuid}": "/port/ports/apps/{igdb_slug}/releases/{app_release_uuid}",
    "/sessions/create": "/session/sessions/create",
    "/sessions/users/{user_id}/sessions": "/users/{user_id}/sessions",
}


def _all_problem_types() -> list[type[YagProblem]]:
    # importing the domain errors modules registers their problem types
    assert yagsvc.account.errors and yagsvc.jukebox.errors and yagsvc.port.errors and yagsvc.session.errors
    found: list[type[YagProblem]] = []
    pending = YagProblem.__subclasses__()
    while pending:
        cls = pending.pop()
        found.append(cls)
        pending.extend(cls.__subclasses__())
    return found


def test_liveness_returns_ok_with_request_id(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"]


def test_readiness_reports_database_state(client: TestClient, db: MagicMock) -> None:
    assert client.get("/readyz").json() == {"status": "ok", "database": "ok"}

    db.execute.side_effect = OperationalError("SELECT 1", None, Exception("down"))
    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unavailable"}


def test_routes_paths(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for served, not_served in ROUTES.items():
        assert served in paths
        assert not_served not in paths


def test_unknown_route_keeps_fastapi_format(client: TestClient) -> None:
    response = client.get("/cluster/status")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"detail": "Not Found"}


def test_openapi_schema_names_do_not_collide(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    names = schema["components"]["schemas"]
    # pydantic falls back to module-qualified or -Input/-Output names when two models share a name
    assert not [n for n in names if "__" in n or n.endswith(("-Input", "-Output"))]
    assert "HTTPValidationError" not in names
    operation_ids = [op["operationId"] for item in schema["paths"].values() for op in item.values()]
    assert len(operation_ids) == len(set(operation_ids))


def test_openapi_documents_problem_responses(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    for path, item in schema["paths"].items():
        for op in item.values():
            assert set(op.get("tags", [])) <= {"account", "app", "health", "jukebox", "port", "session"}
            for code, res in op["responses"].items():
                if int(code) >= 400:
                    assert list(res["content"]) == [PROBLEM_JSON], (path, code)
    components = schema["components"]["schemas"]
    for name in ("UserNotFound", "NodeNotFound", "SessionNotFound", "ValidationProblem", "InternalServerError"):
        assert {"type", "title", "status"} <= set(components[name]["required"]), name
    assert "input" not in components["InvalidParam"]["properties"]


def test_problem_types_are_unique() -> None:
    types = [cls.type for cls in _all_problem_types()]
    assert len(types) == len(set(types))


@pytest.mark.parametrize("problem_cls", _all_problem_types(), ids=lambda c: c.__name__)
def test_detail_template_matches_fields(problem_cls: type[YagProblem]) -> None:
    fields = {f.name: f for f in dataclasses.fields(problem_cls) if f.name not in {"detail", "instance"}}
    values: dict[str, Any] = {name: (1 if f.type is int else "x") for name, f in fields.items()}
    problem = problem_cls(**values)
    assert (problem.detail is None) == (problem_cls.detail_template is None)
