"""ORM models for the ``sessions`` schema."""

import datetime as dt
from typing import Any

from sqlalchemy import TIMESTAMP, BigInteger, FetchedValue, String
from sqlalchemy.dialects.postgresql import ENUM, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from yagsvc.models.base import Base

# existing db type; values must match yagsvc.session.schemas.SessionStatus
SessionStatusType = ENUM(
    "pending",
    "active",
    "paused",
    "closed",
    name="session_status",
    schema="sessions",
    create_type=False,
)


class SessionDAO(Base):
    __tablename__ = "sessions"
    __table_args__ = {"schema": "sessions"}

    id: Mapped[str] = mapped_column(String, primary_key=True)
    app_release_uuid: Mapped[str] = mapped_column(String, nullable=False)
    container: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(SessionStatusType, nullable=False)
    # nullable in the schema, but server-populated and treated as always set (see SessionDC.updated)
    updated: Mapped[dt.datetime] = mapped_column(TIMESTAMP, nullable=True, server_default=FetchedValue())
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ws_conn: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class SessionsLogDAO(Base):
    __tablename__ = "sessions_logs"
    __table_args__ = {"schema": "sessions"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    app_release_uuid: Mapped[str] = mapped_column(String, nullable=False)
    container: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    session_id: Mapped[str] = mapped_column(String, nullable=False)  # sessions.id
    status: Mapped[str] = mapped_column(SessionStatusType, nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ws_conn: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
