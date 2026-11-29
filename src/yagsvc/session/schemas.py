"""Pydantic models that define the session API contract."""

import datetime
import typing as t
from enum import StrEnum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from yagsvc.core.types import EnumByName, IsoDateTime
from yagsvc.jukebox.schemas.container import DcRegion
from yagsvc.models.sessions import SessionDAO


class SessionStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    PAUSED = "paused"
    CLOSED = "closed"


class SessionDC(BaseModel):
    # fields with defaults are always serialized, so mark them as required in the response (OpenAPI) schema
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    class WsConn(BaseModel):
        """Websocket connection parameters."""

        model_config = ConfigDict(json_schema_serialization_defaults_required=True)

        id: str  # unique ws connection id (used as a sticky session cookie value)
        consumer_id: str  # peer_id of the party awaiting for a stream (UA)
        producer_id: str | None = None  # peer_id of the party producing a stream (streamd)

    class Container(BaseModel):
        """Docker container parameters."""

        id: str
        node_id: str
        # stored in sessions.container (and exposed via API) by enum name, e.g. "US_EAST_1"
        region: t.Annotated[DcRegion, EnumByName()]
        cpuset_cpus: list[int]

    app_release_uuid: str
    container: Container | None = None
    updated: IsoDateTime
    user_id: int
    ws_conn: WsConn
    id: str = ""
    status: SessionStatus | None = None

    @classmethod
    def from_sessiondao(cls, sessiondao: SessionDAO) -> t.Self:
        return cls(
            id=sessiondao.id,
            app_release_uuid=sessiondao.app_release_uuid,
            container=SessionDC.Container.model_validate(sessiondao.container) if sessiondao.container else None,
            status=SessionStatus(sessiondao.status),
            user_id=sessiondao.user_id,
            ws_conn=SessionDC.WsConn.model_validate(sessiondao.ws_conn),
            updated=sessiondao.updated.replace(tzinfo=datetime.UTC),
        )


class CreateSessionRequestDTO(BaseModel):
    class CreateSessionWsConn(BaseModel):
        """Websocket connection parameters."""

        id: str  # unique ws connection id (used as a sticky session cookie value)
        consumer_id: str  # peer_id of the party awaiting for a stream (UA)

    app_release_uuid: str
    user_id: int
    ws_conn: CreateSessionWsConn
    preferred_dcs: list[str] | None = Field(default_factory=list)


class CreateSessionResponseDTO(BaseModel):
    session_id: str


class StartSessionRequestDTO(BaseModel):
    class StartSessionWsConn(BaseModel):
        id: str  # must be present for `resume` case
        consumer_id: str  # must be present for `resume` case
        producer_id: str

    ws_conn: StartSessionWsConn


class GetSessionResponseDTO(BaseModel):
    session: SessionDC


class GetSessionsResponseDTO(BaseModel):
    sessions: list[SessionDC]


class SubmitWebRtcStatsRequestDTO(BaseModel):
    stats: str  # json-encoded stats structure
