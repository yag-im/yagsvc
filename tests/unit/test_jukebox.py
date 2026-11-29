"""Unit tests for the jukebox domain (ex-jukeboxsvc): node placement, node lookup and upstream errors."""

import uuid
from datetime import UTC, datetime
from types import MethodType
from unittest import mock
from unittest.mock import MagicMock

import docker.errors
import pytest
import requests
from fastapi.testclient import TestClient

from yagsvc.jukebox.container import Container
from yagsvc.jukebox.errors import (
    CloudInstanceNotFound,
    DockerApiFailed,
    InvalidCloudInstanceRequest,
    docker_errors,
)
from yagsvc.jukebox.node import Node
from yagsvc.jukebox.ovh_cluster import create_cloud_instance
from yagsvc.jukebox.ovh_defs import OvhNodeFlavor
from yagsvc.jukebox.schemas.container import (
    DcRegion,
    GpuModel,
)
from yagsvc.jukebox.service import (
    NodeRequirements,
    pick_best_node,
)

NUM_CPUS_PER_NODE = 8


def mock_container(cpu_cpuset: list[int], cpu_usage: float) -> mock.MagicMock:
    container = mock.MagicMock(spec=Container)
    container.specs = MagicMock()
    container.specs.attrs.cpuset_cpus = cpu_cpuset
    container.stats.cpu_usage_perc = cpu_usage
    return container


def mock_node(region: DcRegion, num_cpus: int, gpu: GpuModel, containers: list[mock.MagicMock]) -> mock.MagicMock:
    node = mock.MagicMock(spec=Node)
    node.id = uuid.uuid4().hex
    node.hw_specs = MagicMock()
    node.hw_specs.cpus = num_cpus
    node.hw_specs.gpus = [gpu]
    node.region = region
    node.created_ts = datetime.now(UTC)
    node.containers = {uuid.uuid4().hex: c for c in containers}
    node.cores_load = MethodType(Node.cores_load, node)
    node.busy_cores = MethodType(Node.busy_cores, node)
    node.free_cores = MethodType(Node.free_cores, node)
    return node


class TestJukebox:
    def test_pick_best_node(self, monkeypatch: pytest.MonkeyPatch):
        from yagsvc.jukebox import service as jukebox

        db = MagicMock()

        def patch_cluster_state(nodes: list[mock.MagicMock]) -> None:
            nodes_by_region: dict[DcRegion, list[mock.MagicMock]] = {}
            for n in nodes:
                nodes_by_region.setdefault(n.region, []).append(n)

            def mock_get_nodes(_db, region=None, init_containers_from_sessions=False):
                if region is None:
                    return nodes
                return nodes_by_region.get(region, [])

            monkeypatch.setattr(jukebox, "get_jukebox_nodes", mock_get_nodes, raising=True)

        # no nodes
        nodes = []
        region = DcRegion.US_WEST_1
        reqs = NodeRequirements(gpu=None)
        patch_cluster_state(nodes)
        best_node = pick_best_node(db, region, reqs)
        assert best_node is None

        # one node in wrong region, one cpu core
        nodes = [
            mock_node(
                region=DcRegion.US_EAST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[
                    mock_container(cpu_cpuset=[7], cpu_usage=67.78),
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[5], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=67.78),
                ],
            ),
        ]
        region = DcRegion.US_WEST_1
        reqs = NodeRequirements(gpu=None)
        patch_cluster_state(nodes)
        best_node = pick_best_node(db, region, reqs)
        assert best_node is None

        # only node in the desired region is fully loaded (negative)
        nodes = [
            mock_node(
                region=DcRegion.US_EAST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[
                    mock_container(cpu_cpuset=[7], cpu_usage=67.78),
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=67.78),
                ],
            ),
            mock_node(
                region=DcRegion.US_WEST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[
                    mock_container(cpu_cpuset=[7], cpu_usage=67.78),
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[4], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[5], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=12.33),
                ],
            ),
        ]
        region = DcRegion.US_WEST_1
        reqs = NodeRequirements(gpu=None)
        patch_cluster_state(nodes)
        best_node = pick_best_node(db, region, reqs)
        assert best_node is None

        # requesting node with dedicated GPU
        nodes = [
            mock_node(
                region=DcRegion.US_WEST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[],
            ),
            mock_node(
                region=DcRegion.US_EAST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.NVIDIA_TESLA_V100S,
                containers=[
                    mock_container(cpu_cpuset=[7], cpu_usage=67.78),
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[4], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=67.78),
                ],
            ),
            mock_node(
                region=DcRegion.US_WEST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.NVIDIA_TESLA_V100S,
                containers=[
                    mock_container(cpu_cpuset=[7], cpu_usage=67.78),
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=67.78),
                ],
            ),
            mock_node(
                region=DcRegion.US_WEST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[
                    mock_container(cpu_cpuset=[7], cpu_usage=67.78),
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[4], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[5], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=12.33),
                ],
            ),
        ]
        region = DcRegion.US_WEST_1
        reqs = NodeRequirements(gpu=GpuModel.NVIDIA_TESLA_V100S)
        patch_cluster_state(nodes)
        best_node = pick_best_node(db, region, reqs)
        assert best_node is not None and best_node == nodes[2] and best_node.free_cores() == {4, 5}

        # stick to a single DC (negative)
        nodes = [
            mock_node(
                region=DcRegion.US_WEST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[
                    mock_container(cpu_cpuset=[7], cpu_usage=67.78),
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[4], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[5], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=12.33),
                ],
            ),
            mock_node(
                region=DcRegion.US_EAST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[4], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[5], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=12.33),
                ],
            ),
        ]
        region = DcRegion.US_WEST_1
        reqs = NodeRequirements(gpu=None)
        patch_cluster_state(nodes)
        best_node = pick_best_node(db, region, reqs)
        assert best_node is None

        # stick to a single DC (positive)
        nodes = [
            mock_node(
                region=DcRegion.US_WEST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[4], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[5], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=12.33),
                ],
            ),
            mock_node(
                region=DcRegion.US_EAST_1,
                num_cpus=NUM_CPUS_PER_NODE,
                gpu=GpuModel.INTEL_UHD_750,
                containers=[
                    mock_container(cpu_cpuset=[6], cpu_usage=99.93),
                    mock_container(cpu_cpuset=[1], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[2], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[3], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[4], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[5], cpu_usage=12.33),
                    mock_container(cpu_cpuset=[0], cpu_usage=12.33),
                ],
            ),
        ]
        region = DcRegion.US_WEST_1
        reqs = NodeRequirements(gpu=None)
        patch_cluster_state(nodes)
        best_node = pick_best_node(db, region, reqs)
        assert best_node is not None and best_node == nodes[0] and best_node.free_cores() == {7}


class TestCluster:
    def test_get_jukebox_node_malformed_id(self):
        from yagsvc.jukebox import cluster

        db = MagicMock()
        query = db.query.return_value
        query.filter_by.return_value.first.return_value = None

        # malformed ids must not reach the DB (postgres raises DataError on invalid uuid syntax)
        assert cluster.get_jukebox_node(db, "nonexistent-node") is None
        query.filter_by.assert_not_called()

        node_id = "1C26AB02-DCDC-4BDB-AB51-D87CB26010C7"
        assert cluster.get_jukebox_node(db, node_id) is None
        query.filter_by.assert_called_once_with(uuid=node_id.lower())

    def test_unknown_node_returns_problem(self, client: TestClient, db: MagicMock):
        db.query.return_value.filter_by.return_value.first.return_value = None
        node_id = str(uuid.uuid4())

        res = client.post(f"/jukebox/nodes/{node_id}/containers/c1/pause")

        assert res.status_code == 404
        assert res.headers["content-type"] == "application/problem+json"
        assert res.json()["type"] == "node-not-found"
        assert res.json()["node_id"] == node_id


class TestUpstreamErrors:
    def test_docker_api_error_becomes_bad_gateway(self):
        response = MagicMock(status_code=500, reason="boom")
        with pytest.raises(DockerApiFailed) as e, docker_errors():
            raise docker.errors.APIError("boom", response=response, explanation="daemon said no")
        assert e.value.detail == "daemon said no"

    def test_unreachable_docker_daemon_becomes_bad_gateway(self):
        with pytest.raises(DockerApiFailed), docker_errors():
            raise requests.ConnectionError("node is down")

    def test_create_instance_with_unsupported_image_is_unprocessable(self):
        with pytest.raises(InvalidCloudInstanceRequest) as e:
            create_cloud_instance(
                region=DcRegion.US_EAST_1,
                flavor=OvhNodeFlavor.L4_90,
                name="jukebox1-us-east-1-dev",
                image="debian13-unknown",
                private_ip=None,
                user_data=None,
            )
        assert e.value.detail == "Unsupported image name: 'debian13-unknown'"

    def test_delete_unknown_instance_returns_not_found(self, client: TestClient, monkeypatch: pytest.MonkeyPatch):
        def fake_delete(instance_id: str) -> None:
            raise CloudInstanceNotFound(instance_id=instance_id)

        monkeypatch.setattr("yagsvc.jukebox.ovh_cluster.ovh_client_delete_cloud_instance", fake_delete)

        res = client.post("/jukebox/ovh/cluster/nodes/i-1/delete")

        assert res.status_code == 404
        assert res.json()["instance_id"] == "i-1"

    def test_missing_cloud_credentials_are_reported(self, client: TestClient):
        res = client.get("/jukebox/ovh/cluster/nodes")

        assert res.status_code == 500
        assert res.json()["type"] == "missing-setting"
        assert res.json()["setting"] == "APP_OVH_APPLICATION_KEY"
