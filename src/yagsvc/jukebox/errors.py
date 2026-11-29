"""RFC 9457 problem types raised by the jukebox domain."""

from collections.abc import Iterator
from contextlib import contextmanager

import docker.errors
import requests

from yagsvc.errors import YagProblem


class ContainerNotFound(YagProblem):
    """No container with the given id exists on the node."""

    type = "container-not-found"
    title = "Container not found"
    status = 404
    detail_template = "Container not found: {container_id}"
    container_id: str


class NodeNotFound(YagProblem):
    """No jukebox node with the given id is registered in the cluster."""

    type = "node-not-found"
    title = "Node not found"
    status = 404
    detail_template = "Node not found: {node_id}"
    node_id: str


class ClusterOutOfResources(YagProblem):
    """No node in the preferred region has free resources; the autoscaler should add one soon."""

    type = "cluster-out-of-resources"
    title = "No resources available in the cluster"
    status = 503


class AppCloneFailed(YagProblem):
    """Cloning the app into the user's appstor space failed."""

    type = "app-clone-failed"
    title = "App clone failed"
    status = 502


class DockerApiFailed(YagProblem):
    """Docker daemon of a cluster node is unreachable or rejected the request."""

    type = "docker-api-failed"
    title = "Docker API request failed"
    status = 502


class CloudApiFailed(YagProblem):
    """OVH or OpenStack API is unreachable or rejected the request."""

    type = "cloud-api-failed"
    title = "Cloud API request failed"
    status = 502


class CloudInstanceNotFound(YagProblem):
    """No cloud instance with the given id exists in any region."""

    type = "cloud-instance-not-found"
    title = "Cloud instance not found"
    status = 404
    detail_template = "Cloud instance not found in any region: {instance_id}"
    instance_id: str


class InvalidCloudInstanceRequest(YagProblem):
    """Cloud instance parameters (name, image, flavor) are not supported."""

    type = "invalid-cloud-instance-request"
    title = "Invalid cloud instance request"
    status = 422


@contextmanager
def docker_errors() -> Iterator[None]:
    """Converts errors raised by the docker client of a cluster node into :class:`DockerApiFailed`."""
    try:
        yield
    except docker.errors.APIError as e:
        raise DockerApiFailed(detail=str(e.explanation)) from e
    except (docker.errors.DockerException, requests.RequestException) as e:
        raise DockerApiFailed(detail=str(e)) from e
