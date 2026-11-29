"""Data access for app sessions.

Kept free of other domains' imports: jukebox derives node containers from the sessions read here.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from yagsvc.core.decorators import log_input_output
from yagsvc.models.sessions import SessionDAO
from yagsvc.session.errors import SessionConflict, SessionNotFound
from yagsvc.session.schemas import CreateSessionRequestDTO, SessionDC, SessionStatus


@dataclass
class UpdateSessionDC:
    id: str
    app_release_uuid: str | None = None
    container: SessionDC.Container | None = None
    status: SessionStatus | None = None
    user_id: int | None = None
    ws_conn: SessionDC.WsConn | None = None


def _ensure_single_row_touched(session_id: str, rows: int) -> None:
    if rows == 0:
        raise SessionNotFound(session_id=session_id)
    if rows > 1:
        raise SessionConflict(detail="Multiple sessions touched, this is unexpected, please investigate")


def delete_session(db: Session, session_id: str) -> None:
    rows = db.query(SessionDAO).filter(SessionDAO.id == session_id).delete()
    _ensure_single_row_touched(session_id, rows)
    db.commit()


def update_session(db: Session, session: UpdateSessionDC) -> None:
    upd_params = {}
    if session.status:
        upd_params[SessionDAO.status] = session.status.value
    if session.ws_conn:
        upd_params[SessionDAO.ws_conn] = session.ws_conn.model_dump(mode="json")
    if session.container:
        upd_params[SessionDAO.container] = session.container.model_dump(mode="json")
    rows = db.query(SessionDAO).filter(SessionDAO.id == session.id).update(upd_params)
    _ensure_single_row_touched(session.id, rows)
    db.commit()


def create_session(db: Session, req: CreateSessionRequestDTO) -> str:
    """Creates a new pending session (without a container) and returns its id."""
    session_id = str(uuid.uuid4())
    db.add(
        SessionDAO(
            id=session_id,
            app_release_uuid=req.app_release_uuid,
            user_id=req.user_id,
            ws_conn=SessionDC.WsConn(
                id=req.ws_conn.id,
                consumer_id=req.ws_conn.consumer_id,
                producer_id=None,
            ).model_dump(mode="json"),
            status=SessionStatus.PENDING.value,
        )
    )
    db.commit()
    return session_id


@log_input_output
def get_session(db: Session, session_id: str) -> SessionDC:
    session = db.query(SessionDAO).filter(SessionDAO.id == session_id).first()
    if not session:
        raise SessionNotFound(session_id=session_id)
    return SessionDC.from_sessiondao(session)


@log_input_output
def get_user_sessions(db: Session, user_id: int) -> list[SessionDC]:
    sessions = db.query(SessionDAO).filter(SessionDAO.user_id == user_id).all()
    return [SessionDC.from_sessiondao(s) for s in sessions]


@log_input_output
def get_consumer_sessions(db: Session, consumer_id: str) -> list[SessionDC]:
    sessions = db.query(SessionDAO).filter(SessionDAO.ws_conn["consumer_id"].astext == consumer_id).all()
    return [SessionDC.from_sessiondao(s) for s in sessions]


@log_input_output
def get_producer_sessions(db: Session, producer_id: str) -> list[SessionDC]:
    sessions = db.query(SessionDAO).filter(SessionDAO.ws_conn["producer_id"].astext == producer_id).all()
    return [SessionDC.from_sessiondao(s) for s in sessions]


def get_sessions(db: Session, node_id: str | None = None) -> list[SessionDC]:
    query = db.query(SessionDAO)
    if node_id is not None:
        query = query.filter(SessionDAO.container["node_id"].astext == node_id)
    return [SessionDC.from_sessiondao(s) for s in query.all()]
