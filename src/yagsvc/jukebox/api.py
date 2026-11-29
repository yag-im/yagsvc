"""Jukebox endpoints, mounted under ``/jukebox``."""

from fastapi import APIRouter, BackgroundTasks
from fastapi_rfc9457 import InternalServerError
from fastapi_rfc9457.builtins import ValidationProblem
from fastapi_rfc9457.server import problems

from yagsvc.api.dependencies import SessionDep
from yagsvc.errors import MissingSetting
from yagsvc.jukebox.cluster import get_jukebox_nodes, get_jukebox_nodes_update
from yagsvc.jukebox.cluster_scaler import scale_jukebox_cluster, sync_cluster_state
from yagsvc.jukebox.errors import (
    AppCloneFailed,
    CloudApiFailed,
    CloudInstanceNotFound,
    ClusterOutOfResources,
    ContainerNotFound,
    DockerApiFailed,
    InvalidCloudInstanceRequest,
    NodeNotFound,
)
from yagsvc.jukebox.ovh_cluster import create_cloud_instance, delete_cloud_instance, get_all_nodes
from yagsvc.jukebox.ovh_defs import OvhClusterNodeDescr
from yagsvc.jukebox.schemas.cluster import (
    ClusterStateResponseDTO,
    ClusterUsageResponseDTO,
    NodeDTO,
    PullContainerImageRequestDTO,
)
from yagsvc.jukebox.schemas.container import (
    ResumeContainerRequestDTO,
    RunContainerRequestDTO,
    RunContainerResponseDTO,
)
from yagsvc.jukebox.schemas.ovh_cluster import CreateCloudInstanceRequestDTO, CreateCloudInstanceResponseDTO
from yagsvc.jukebox.service import (
    cluster_status,
    pause_container,
    pull_image,
    resume_container,
    run_container,
    stop_container,
)

router = APIRouter()

_CLOUD_PROBLEMS = (CloudApiFailed, MissingSetting, InternalServerError)


# containers


@router.post(
    "/nodes/{node_id}/containers/{container_id}/pause",
    status_code=204,
    operation_id="pause_container",
    responses=problems(NodeNotFound, ContainerNotFound, ValidationProblem, DockerApiFailed, InternalServerError),
)
def container_pause(node_id: str, container_id: str, db: SessionDep) -> None:
    """Pauses a running container."""
    pause_container(db, node_id, container_id)


@router.post(
    "/containers/run",
    operation_id="run_container",
    responses=problems(
        ValidationProblem,
        AppCloneFailed,
        DockerApiFailed,
        ClusterOutOfResources,
        MissingSetting,
        InternalServerError,
    ),
)
def container_run(run_specs: RunContainerRequestDTO, db: SessionDep) -> RunContainerResponseDTO:
    """Runs a new container on the most suitable cluster node."""
    return run_container(db, run_specs)


@router.post(
    "/nodes/{node_id}/containers/{container_id}/stop",
    status_code=204,
    operation_id="stop_container",
    responses=problems(NodeNotFound, ValidationProblem, DockerApiFailed, InternalServerError),
)
def container_stop(node_id: str, container_id: str, db: SessionDep) -> None:
    """Stops a running container."""
    stop_container(db, node_id, container_id)


@router.post(
    "/nodes/{node_id}/containers/{container_id}/resume",
    status_code=204,
    operation_id="resume_container",
    responses=problems(NodeNotFound, ContainerNotFound, ValidationProblem, DockerApiFailed, InternalServerError),
)
def container_resume(node_id: str, container_id: str, req: ResumeContainerRequestDTO, db: SessionDep) -> None:
    """Resumes a paused container."""
    resume_container(db, node_id, container_id, req)


# cluster


@router.get("/cluster/status", operation_id="get_cluster_status", responses=problems(InternalServerError))
def cluster_status_endpoint(db: SessionDep) -> ClusterUsageResponseDTO:
    """Returns cluster usage per region."""
    return cluster_status(db)


@router.post(
    "/cluster/pull_image",
    status_code=204,
    operation_id="pull_cluster_image",
    responses=problems(ValidationProblem, InternalServerError),
)
def cluster_pull_image(image: PullContainerImageRequestDTO, db: SessionDep, background_tasks: BackgroundTasks) -> None:
    """Pulls specified image onto all available cluster nodes (in the background)."""
    background_tasks.add_task(pull_image, get_jukebox_nodes(db), image)


@router.get(
    "/cluster/state",
    operation_id="get_cluster_state",
    responses=problems(DockerApiFailed, InternalServerError),
)
async def cluster_state(db: SessionDep) -> ClusterStateResponseDTO:
    """Returns current state of all jukebox cluster nodes,
    fetched directly from Docker daemons on all jukebox nodes."""
    nodes = await get_jukebox_nodes_update(db)
    return ClusterStateResponseDTO(nodes=[NodeDTO.from_node(n) for n in nodes])


@router.post("/cluster/scale", status_code=204, operation_id="scale_cluster", responses=problems(*_CLOUD_PROBLEMS))
def cluster_scale(db: SessionDep) -> None:
    """Scales the jukebox cluster: adds nodes when CPU utilization exceeds threshold,
    removes old underutilized nodes, and syncs the OVH cluster state with SQL cluster schema."""
    scale_jukebox_cluster(db)


@router.post(
    "/cluster/state/sync", status_code=204, operation_id="sync_cluster_state", responses=problems(*_CLOUD_PROBLEMS)
)
def cluster_state_sync(db: SessionDep) -> None:
    """Syncs cluster state with OVH API: updates SQL tables in "cluster" schema with the current list of nodes."""
    sync_cluster_state(db)


# OVH cluster


@router.get("/ovh/cluster/nodes", operation_id="get_ovh_cluster_nodes", responses=problems(*_CLOUD_PROBLEMS))
def ovh_cluster_nodes() -> list[OvhClusterNodeDescr]:
    """Returns list of all nodes in the OVH cluster."""
    return get_all_nodes()


@router.post(
    "/ovh/cluster/nodes/create",
    operation_id="create_ovh_cluster_node",
    responses=problems(ValidationProblem, InvalidCloudInstanceRequest, *_CLOUD_PROBLEMS),
)
def ovh_cluster_node_create(req: CreateCloudInstanceRequestDTO) -> CreateCloudInstanceResponseDTO:
    """Creates a new cloud instance in the OVH cluster.
    Only jukebox nodes can be created that way;
    appstor node requirements are handled differently (e.g. block storage creation and volume attach), so use infra's
    add_appstor.sh script.
    """
    instance_id = create_cloud_instance(
        region=req.region,
        flavor=req.flavor,
        name=req.name,
        image=req.image,
        private_ip=None,
        user_data=None,
    )
    return CreateCloudInstanceResponseDTO(id=instance_id)


@router.post(
    "/ovh/cluster/nodes/{node_id}/delete",
    status_code=204,
    operation_id="delete_ovh_cluster_node",
    responses=problems(ValidationProblem, CloudInstanceNotFound, *_CLOUD_PROBLEMS),
)
def ovh_cluster_node_delete(node_id: str) -> None:
    """Deletes a node from the OVH cluster."""
    delete_cloud_instance(instance_id=node_id)
