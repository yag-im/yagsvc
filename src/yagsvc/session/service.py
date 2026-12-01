"""Business logic for the app sessions lifecycle: create (run or resume), start, pause and close."""

import logging

from fastapi_rfc9457 import Problem
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from yagsvc.app import service as app
from yagsvc.app.schemas import (
    AppWsConnDC,
    ContainerOpDescr,
    PauseAppRequestDTO,
    ResumeAppRequestDTO,
    RunAppRequestDTO,
    StopAppRequestDTO,
)
from yagsvc.core.decorators import log_input_output
from yagsvc.jukebox.errors import ClusterOutOfResources
from yagsvc.session import repository
from yagsvc.session.errors import SessionConflict, SessionNotFound, SessionsQuotaExceeded
from yagsvc.session.repository import UpdateSessionDC
from yagsvc.session.schemas import (
    CreateSessionRequestDTO,
    CreateSessionResponseDTO,
    SessionDC,
    SessionStatus,
    StartSessionRequestDTO,
)

log = logging.getLogger(__name__)

# TODO: handle through the quotas service/table
MAX_USER_SESSIONS = 1
MAX_CPU_CORE_ALLOCATION_ATTEMPTS = 3


@log_input_output
def create_session(db: Session, req: CreateSessionRequestDTO) -> CreateSessionResponseDTO:
    user_sessions = repository.get_user_sessions(db, req.user_id)
    if len(user_sessions) > MAX_USER_SESSIONS:
        raise SessionsQuotaExceeded(user_id=req.user_id)
    for session in user_sessions:
        if session.app_release_uuid == req.app_release_uuid:
            if session.status != SessionStatus.PAUSED:
                # possible causes:
                #   - "fast-click": same app was quickly started more than once
                #   - same app was requested to be run in a new tab
                raise SessionConflict(detail=f"found existing session in a non-paused state (id: {session.id})")
            if not session.container:
                raise SessionConflict(detail=f"found paused session without a container (id: {session.id})")
            # updating session primarily to reset old ws_conn.producer_id so it couldn't control resumed session
            # consumer_id and id may be also switched in a session resume flow
            repository.update_session(
                db,
                UpdateSessionDC(
                    id=session.id,
                    status=SessionStatus.PENDING,
                    ws_conn=SessionDC.WsConn(
                        id=req.ws_conn.id,
                        consumer_id=req.ws_conn.consumer_id,
                    ),
                ),
            )
            app.resume_app(
                db,
                ResumeAppRequestDTO(
                    container=ContainerOpDescr(id=session.container.id, node_id=session.container.node_id),
                    ws_conn=AppWsConnDC(id=req.ws_conn.id, consumer_id=req.ws_conn.consumer_id),
                ),
            )
            # start_session (resume) will be called later, from sigsvc
            return CreateSessionResponseDTO(session_id=session.id)
    if len(user_sessions) >= MAX_USER_SESSIONS:
        raise SessionsQuotaExceeded(user_id=req.user_id)

    # the session must be created (and committed) before the app runs to avoid dup sessions (sessions.user_id is a
    # unique key); container params are set after a successful app run, producer_id is set later by start_session
    try:
        session_id = repository.create_session(db, req)
    except IntegrityError as e:
        raise SessionsQuotaExceeded(user_id=req.user_id) from e
    run_app_req = RunAppRequestDTO(
        app_release_uuid=req.app_release_uuid,
        user_id=req.user_id,
        preferred_dcs=req.preferred_dcs,
        ws_conn=AppWsConnDC(id=req.ws_conn.id, consumer_id=req.ws_conn.consumer_id),
    )
    for attempt in range(1, MAX_CPU_CORE_ALLOCATION_ATTEMPTS + 1):
        run_app_res = app.run_app(db, run_app_req)
        container = SessionDC.Container(
            id=run_app_res.container.id,
            node_id=run_app_res.container.node_id,
            region=run_app_res.container.region,
            cpuset_cpus=run_app_res.container.cpuset_cpus,
        )
        try:
            repository.update_session(db, UpdateSessionDC(id=session_id, container=container))
        except IntegrityError:
            # a concurrent session took the same node core first: the unique (node_id, core) index on
            # sessions.container rejected ours, so drop this container and run the app again on another core
            db.rollback()
            log.warning(
                "core %s on node %s is already taken, re-running container %s (attempt %d/%d)",
                container.cpuset_cpus,
                container.node_id,
                container.id,
                attempt,
                MAX_CPU_CORE_ALLOCATION_ATTEMPTS,
            )
            _stop_container_quietly(db, container.id, container.node_id)
            continue
        return CreateSessionResponseDTO(session_id=session_id)
    raise ClusterOutOfResources(
        detail=f"failed to allocate a free cpu core after {MAX_CPU_CORE_ALLOCATION_ATTEMPTS} attempts"
    )


def _stop_container_quietly(db: Session, container_id: str, node_id: str) -> None:
    try:
        app.stop_app(db, StopAppRequestDTO(container=ContainerOpDescr(id=container_id, node_id=node_id)))
    except Problem as e:
        # e.g. node is unreachable; a surviving container is reaped by the jobs' orphaned containers sweep
        log.warning("failed to stop container %s: %s", container_id, e)


@log_input_output
def pause_session(db: Session, session_id: str) -> None:
    session = repository.get_session(db, session_id)
    if not session.container:
        raise SessionConflict(detail="session.container is empty")
    app.pause_app(
        db, PauseAppRequestDTO(container=ContainerOpDescr(id=session.container.id, node_id=session.container.node_id))
    )
    repository.update_session(db, UpdateSessionDC(id=session_id, status=SessionStatus.PAUSED))


@log_input_output
def start_session(db: Session, session_id: str, req: StartSessionRequestDTO) -> None:
    session = repository.get_session(db, session_id)
    session.ws_conn.producer_id = req.ws_conn.producer_id
    repository.update_session(db, UpdateSessionDC(id=session_id, status=SessionStatus.ACTIVE, ws_conn=session.ws_conn))
    # in case session was in a PAUSED state, app will resume as part of the "create_session" call


@log_input_output
def close_session(db: Session, session_id: str) -> None:
    try:
        session = repository.get_session(db, session_id)
        if session.status in {SessionStatus.PAUSED, SessionStatus.ACTIVE} and session.container:
            try:
                app.stop_app(
                    db,
                    StopAppRequestDTO(
                        container=ContainerOpDescr(id=session.container.id, node_id=session.container.node_id)
                    ),
                )
            except Problem as e:
                # e.g. node is unreachable; a surviving container is reaped by the jobs' orphaned containers sweep
                log.warning(
                    "failed to stop container %s, closing session %s anyway: %s",
                    session.container.id,
                    session_id,
                    e,
                )
        repository.delete_session(db, session_id)
    except SessionNotFound:
        log.warning("session %s was already closed", session_id)
