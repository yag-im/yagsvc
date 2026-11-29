"""Session endpoints (/sessions)."""

from fastapi import APIRouter
from fastapi_rfc9457 import InternalServerError
from fastapi_rfc9457.builtins import ValidationProblem
from fastapi_rfc9457.server import problems

from yagsvc.api.dependencies import SessionDep
from yagsvc.errors import AppReleaseNotFound, MissingSetting
from yagsvc.jukebox.errors import (
    AppCloneFailed,
    ClusterOutOfResources,
    ContainerNotFound,
    DockerApiFailed,
    NodeNotFound,
)
from yagsvc.session import repository, service
from yagsvc.session.errors import SessionConflict, SessionNotFound, SessionsQuotaExceeded
from yagsvc.session.schemas import (
    CreateSessionRequestDTO,
    CreateSessionResponseDTO,
    GetSessionResponseDTO,
    GetSessionsResponseDTO,
    StartSessionRequestDTO,
    SubmitWebRtcStatsRequestDTO,
)
from yagsvc.session.stats import submit_webrtc_stats

router = APIRouter()


@router.post(
    "/sessions/create",
    operation_id="create_session",
    responses=problems(
        AppReleaseNotFound,
        NodeNotFound,
        ContainerNotFound,
        SessionConflict,
        ValidationProblem,
        SessionsQuotaExceeded,
        AppCloneFailed,
        DockerApiFailed,
        ClusterOutOfResources,
        MissingSetting,
        InternalServerError,
    ),
)
def create_session(req: CreateSessionRequestDTO, db: SessionDep) -> CreateSessionResponseDTO:
    """Creates a new session (runs the app) or resumes a paused session of the same app."""
    return service.create_session(db, req)


@router.post(
    "/sessions/{session_id}/start",
    operation_id="start_session",
    responses=problems(SessionNotFound, ValidationProblem, InternalServerError),
)
def start_session(session_id: str, req: StartSessionRequestDTO, db: SessionDep) -> str:
    """Starts a new or resumes a paused session."""
    service.start_session(db, session_id, req)
    return ""


@router.post(
    "/sessions/{session_id}/pause",
    operation_id="pause_session",
    responses=problems(
        SessionNotFound,
        NodeNotFound,
        ContainerNotFound,
        SessionConflict,
        ValidationProblem,
        DockerApiFailed,
        InternalServerError,
    ),
)
def pause_session(session_id: str, db: SessionDep) -> str:
    """Pauses an active session."""
    service.pause_session(db, session_id)
    return ""


@router.post(
    "/sessions/{session_id}/close",
    operation_id="close_session",
    responses=problems(ValidationProblem, InternalServerError),
)
def close_session(session_id: str, db: SessionDep) -> str:
    """Closes and removes session."""
    service.close_session(db, session_id)
    return ""


@router.post(
    "/sessions/{session_id}/stats",
    operation_id="submit_stats",
    responses=problems(SessionNotFound, SessionConflict, ValidationProblem, InternalServerError),
)
def submit_stats(session_id: str, req: SubmitWebRtcStatsRequestDTO, db: SessionDep) -> str:
    """Submit webrtc stats for a given session."""
    submit_webrtc_stats(db, session_id, req)
    return ""


@router.get(
    "/sessions/{session_id}",
    operation_id="get_session",
    responses=problems(SessionNotFound, ValidationProblem, InternalServerError),
)
def get_session(session_id: str, db: SessionDep) -> GetSessionResponseDTO:
    """Get existing session."""
    return GetSessionResponseDTO(session=repository.get_session(db, session_id))


@router.get("/sessions", operation_id="get_sessions", responses=problems(ValidationProblem, InternalServerError))
def get_sessions(db: SessionDep, node_id: str | None = None) -> GetSessionsResponseDTO:
    """Get all sessions."""
    return GetSessionsResponseDTO(sessions=repository.get_sessions(db, node_id=node_id))


@router.get(
    "/sessions/consumers/{consumer_id}/sessions",
    operation_id="get_consumer_sessions",
    responses=problems(ValidationProblem, InternalServerError),
)
def get_consumer_sessions(consumer_id: str, db: SessionDep) -> GetSessionsResponseDTO:
    """Get consumer sessions."""
    return GetSessionsResponseDTO(sessions=repository.get_consumer_sessions(db, consumer_id))


@router.get(
    "/sessions/producers/{producer_id}/sessions",
    operation_id="get_producer_sessions",
    responses=problems(ValidationProblem, InternalServerError),
)
def get_producer_sessions(producer_id: str, db: SessionDep) -> GetSessionsResponseDTO:
    """Get producer sessions."""
    return GetSessionsResponseDTO(sessions=repository.get_producer_sessions(db, producer_id))


@router.get(
    "/sessions/users/{user_id}/sessions",
    operation_id="get_user_sessions",
    responses=problems(ValidationProblem, InternalServerError),
)
def get_user_sessions(user_id: int, db: SessionDep) -> GetSessionsResponseDTO:
    """Get user sessions."""
    return GetSessionsResponseDTO(sessions=repository.get_user_sessions(db, user_id))
