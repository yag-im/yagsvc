"""Unit tests for the app domain (ex-appsvc): API contract and in-process calls to the jukebox domain."""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects.postgresql import psycopg

from yagsvc.app import service
from yagsvc.app.schemas import AppReleaseDetails, MyStuffType, RunAppRequestDTO
from yagsvc.jukebox.errors import ContainerNotFound, NodeNotFound
from yagsvc.jukebox.schemas.container import DcRegion, GpuModel, RunContainerResponseDTO
from yagsvc.models.games import AppReleaseDAO
from yagsvc.models.stats import UsersDcsDAO

CONTAINER_OP = {"container": {"id": "c1", "node_id": "n1"}}
TEST_USER_ID = 0
TEST_DATA_CENTERS = ["us-west-1", "us-east-1", "eu-central-1"]


def _app_release(**overrides: object) -> AppReleaseDetails:
    data = {
        "app_reqs": {"screen_width": 320, "screen_height": 200, "color_bits": 8, "hw": {"gpu": "NVIDIA_L4"}},
        "companies": [],
        "distro": {"files": [], "format": "zip", "url": "u"},
        "igdb": {"id": 1, "slug": "doom"},
        "id": 1,
        "media_assets": {},
        "platform": {"id": 13, "slug": "dos"},
        "refs": {},
        "runner": {"name": "dosbox"},
        "uuid": "r1",
    }
    return AppReleaseDetails.model_validate(data | overrides)


class TestApi:
    def test_stop_app(self, client: TestClient, db: MagicMock):
        with patch("yagsvc.app.service.jukebox.stop_container") as stop_container:
            res = client.post("/apps/stop", json=CONTAINER_OP)
        assert res.status_code == 200
        stop_container.assert_called_once_with(db, "n1", "c1")

    @pytest.mark.parametrize("problem", [ContainerNotFound(container_id="c1"), NodeNotFound(node_id="n1")])
    def test_stop_app_already_stopped(self, client: TestClient, problem: Exception):
        with patch("yagsvc.app.service.jukebox.stop_container", side_effect=problem):
            res = client.post("/apps/stop", json=CONTAINER_OP)
        assert res.status_code == 200

    def test_validation_error(self, client: TestClient):
        res = client.post("/apps/pause", json={"container": {}})
        assert res.status_code == 422
        assert res.headers["content-type"] == "application/problem+json"
        assert {tuple(e["loc"]) for e in res.json()["errors"]} == {
            ("body", "container", "id"),
            ("body", "container", "node_id"),
        }

    def test_jukebox_problem_is_propagated(self, client: TestClient):
        with patch("yagsvc.app.service.jukebox.pause_container", side_effect=ContainerNotFound(container_id="c1")):
            res = client.post("/apps/pause", json=CONTAINER_OP)
        assert res.status_code == 404
        assert res.json()["type"] == "container-not-found"

    def test_unknown_error(self, client: TestClient):
        with patch("yagsvc.app.service.jukebox.stop_container", side_effect=RuntimeError("db password is secret")):
            res = client.post("/apps/stop", json=CONTAINER_OP)
        assert res.status_code == 500
        assert res.headers["content-type"] == "application/problem+json"
        assert "secret" not in res.text

    def test_app_release_not_found(self, client: TestClient):
        res = client.get("/apps/not-a-uuid")
        assert res.status_code == 404
        assert res.json()["type"] == "app-release-not-found"
        assert res.json()["app_release_uuid"] == "not-a-uuid"

    def test_search_apps_acl(self, client: TestClient):
        with patch("yagsvc.app.service.search_apps_acl", return_value=["Doom"]):
            res = client.post("/apps/search/acl", json={"app_name": "doom"})
        assert res.status_code == 200
        assert res.json() == {"acl": ["Doom"]}

    def test_enums_published_by_name(self, client: TestClient):
        schemas = client.get("/openapi.json").json()["components"]["schemas"]
        assert schemas["MyStuffType"]["enum"] == ["FAVORITES", "RECENTLY_PLAYED"]
        assert "NVIDIA_L4" in schemas["AppGpuModel"]["enum"]

    def test_my_stuff_accepted(self, client: TestClient):
        with patch("yagsvc.app.service.search_apps_acl", return_value=[]) as search_apps_acl:
            res = client.post("/apps/search/acl", json={"my_stuff": "FAVORITES"})
        assert res.status_code == 200
        assert search_apps_acl.call_args.args[1].my_stuff == MyStuffType.FAVORITES

    def test_my_stuff_rejected_lowercase(self, client: TestClient):
        res = client.post("/apps/search/acl", json={"my_stuff": "favorites"})
        assert res.status_code == 422
        assert res.json()["errors"][0]["loc"] == ["body", "my_stuff"]


class TestService:
    def test_release_uuidv4_loaded_as_str(self):
        # psycopg returns native uuid columns as uuid.UUID; DTOs expect str
        dialect = psycopg.dialect()
        col_type = AppReleaseDAO.__table__.c.uuidv4.type
        process = col_type.dialect_impl(dialect).result_processor(dialect, None)
        assert process is not None
        value = "f22fc39e-8190-4c0f-b462-fdc7daddbdb6"
        assert process(uuid.UUID(value)) == value
        assert process(None) is None

    def test_get_preferred_dcs(self):
        db = MagicMock()
        first = db.query.return_value.filter.return_value.first

        def preferred_dcs(dcs: dict[str, list[float]] | None) -> list[str]:
            first.return_value = None if dcs is None else UsersDcsDAO(user_id=TEST_USER_ID, dcs=dcs)
            return service.get_preferred_dcs(db, TEST_USER_ID, TEST_DATA_CENTERS)

        # new user
        assert preferred_dcs(None) == TEST_DATA_CENTERS
        # user with 1 known DC
        assert preferred_dcs({"us-west-1": [1.0, 1.3]}) == ["us-east-1", "eu-central-1", "us-west-1"]
        # user with 1 known good DC
        assert preferred_dcs({"us-west-1": [0.037, 0.045]}) == ["us-west-1", "us-east-1", "eu-central-1"]
        # user with 1 known good DC
        assert preferred_dcs({"us-west-1": [0.067, 0.087], "us-east-1": [0.037, 0.045]}) == [
            "us-east-1",
            "eu-central-1",
            "us-west-1",
        ]
        # user from West US with 2 known DCs
        # TODO: make it smart and don't go further to the East if West is already the best)
        assert preferred_dcs({"us-west-1": [1.0, 1.1], "us-east-1": [2.0, 2.1]}) == [
            "eu-central-1",
            "us-west-1",
            "us-east-1",
        ]
        # user from EU with 2 known DCs
        assert preferred_dcs({"us-west-1": [2.0, 2.1], "us-east-1": [1.0, 1.1]}) == [
            "eu-central-1",
            "us-east-1",
            "us-west-1",
        ]
        # user with 3 known DCs
        assert preferred_dcs({"us-west-1": [2.0, 2.3], "us-east-1": [1.0, 0.4], "eu-central-1": [1.5, 1.6]}) == [
            "us-east-1",
            "eu-central-1",
            "us-west-1",
        ]

    def test_pause_app_calls_jukebox(self, client: TestClient, db: MagicMock):
        with patch("yagsvc.app.service.jukebox.pause_container") as pause_container:
            res = client.post("/apps/pause", json=CONTAINER_OP)
        assert res.status_code == 200
        pause_container.assert_called_once_with(db, "n1", "c1")

    def test_resume_app_passes_ws_conn_to_jukebox(self, client: TestClient, db: MagicMock):
        req = CONTAINER_OP | {"ws_conn": {"id": "w1", "consumer_id": "p1"}}
        with patch("yagsvc.app.service.jukebox.resume_container") as resume_container:
            res = client.post("/apps/resume", json=req)
        assert res.status_code == 200
        args = resume_container.call_args.args
        assert args[:3] == (db, "n1", "c1")
        assert args[3].ws_conn.model_dump() == {"consumer_id": "p1", "id": "w1"}

    def test_run_app_builds_jukebox_request(self, monkeypatch: pytest.MonkeyPatch):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None  # no RTT stats for the user yet
        monkeypatch.setattr(service, "get_app_release", lambda *_: _app_release())
        run_container = MagicMock(
            return_value=RunContainerResponseDTO.model_validate(
                {
                    "node": {"id": "n1", "api_uri": "http://n1:2375", "region": "us-east-1"},
                    "container": {"id": "c1", "cpuset_cpus": [3]},
                }
            )
        )
        monkeypatch.setattr(service.jukebox, "run_container", run_container)

        res = service.run_app(
            db,
            RunAppRequestDTO.model_validate(
                {"app_release_uuid": "r1", "user_id": 7, "ws_conn": {"id": "w1", "consumer_id": "p1"}},
            ),
        )

        assert res.container.model_dump() == {"id": "c1", "node_id": "n1", "region": "us-east-1", "cpuset_cpus": [3]}
        req = run_container.call_args.args[1]
        assert req.preferred_dcs == [DcRegion.US_WEST_1, DcRegion.US_EAST_1, DcRegion.EU_CENTRAL_1]
        # app GPU models (published by name) map onto the jukebox ones
        assert req.reqs.hw.gpu == GpuModel.NVIDIA_L4
        # runner version comes from the runners config, tiny screens are doubled, color depth is clamped
        assert req.reqs.container.runner.ver == "0.74"
        assert (req.reqs.app.screen_width, req.reqs.app.screen_height, req.reqs.app.color_bits) == (640, 400, 16)
