"""App endpoints (/apps)."""

from fastapi import APIRouter
from fastapi_rfc9457 import InternalServerError
from fastapi_rfc9457.builtins import ValidationProblem
from fastapi_rfc9457.server import problems

from yagsvc.api.dependencies import SessionDep
from yagsvc.app import service
from yagsvc.app.schemas import (
    AppReleaseDetails,
    PauseAppRequestDTO,
    ResumeAppRequestDTO,
    RunAppRequestDTO,
    RunAppResponseDTO,
    SearchAppsAclRequestDTO,
    SearchAppsAclResponseDTO,
    SearchAppsRequestDTO,
    SearchAppsResponseDTO,
    StopAppRequestDTO,
)
from yagsvc.errors import AppReleaseNotFound, MissingSetting
from yagsvc.jukebox.errors import (
    AppCloneFailed,
    ClusterOutOfResources,
    ContainerNotFound,
    DockerApiFailed,
    NodeNotFound,
)

router = APIRouter(prefix="/apps")


@router.get(
    "/{app_release_uuid}",
    operation_id="get_app_release",
    responses=problems(AppReleaseNotFound, ValidationProblem, InternalServerError),
)
def get_app_release(app_release_uuid: str, db: SessionDep) -> AppReleaseDetails:
    """Gets app release details."""
    return service.get_app_release(db, app_release_uuid)


@router.post(
    "/run",
    operation_id="run_app",
    responses=problems(
        AppReleaseNotFound,
        ValidationProblem,
        AppCloneFailed,
        DockerApiFailed,
        ClusterOutOfResources,
        MissingSetting,
        InternalServerError,
    ),
)
def run_app(req: RunAppRequestDTO, db: SessionDep) -> RunAppResponseDTO:
    """Runs a new app."""
    return service.run_app(db, req)


@router.post(
    "/pause",
    operation_id="pause_app",
    responses=problems(NodeNotFound, ContainerNotFound, ValidationProblem, DockerApiFailed, InternalServerError),
)
def pause_app(req: PauseAppRequestDTO, db: SessionDep) -> str:
    """Pauses a running app."""
    service.pause_app(db, req)
    return ""


@router.post(
    "/resume",
    operation_id="resume_app",
    responses=problems(NodeNotFound, ContainerNotFound, ValidationProblem, DockerApiFailed, InternalServerError),
)
def resume_app(req: ResumeAppRequestDTO, db: SessionDep) -> str:
    """Resumes a paused app.

    May require a context switch (sigsvc server change) so it accepts a new set of ws_conn parameters.
    """
    service.resume_app(db, req)
    return ""


@router.post(
    "/stop",
    operation_id="stop_app",
    responses=problems(ValidationProblem, DockerApiFailed, InternalServerError),
)
def stop_app(req: StopAppRequestDTO, db: SessionDep) -> str:
    """Stops a running app."""
    service.stop_app(db, req)
    return ""


@router.post(
    "/search/acl",
    operation_id="search_apps_acl",
    responses=problems(ValidationProblem, InternalServerError),
)
def search_apps_acl(req: SearchAppsAclRequestDTO, db: SessionDep) -> SearchAppsAclResponseDTO:
    """Search apps helper: auto-complete lists."""
    return SearchAppsAclResponseDTO(acl=service.search_apps_acl(db, req))


@router.post(
    "/search",
    operation_id="search_apps",
    responses=problems(ValidationProblem, InternalServerError),
)
def search_apps(req: SearchAppsRequestDTO, db: SessionDep) -> SearchAppsResponseDTO:
    """Search apps."""
    return SearchAppsResponseDTO(apps=service.search_apps(db, req))
