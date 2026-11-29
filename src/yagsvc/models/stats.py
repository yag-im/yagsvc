"""ORM models for the ``stats`` schema."""

from typing import Any

from sqlalchemy import BigInteger, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from yagsvc.models.base import Base


class WebRTCStatsLogsDAO(Base):
    __tablename__ = "webrtc_stats_logs"
    __table_args__ = {"schema": "stats"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    app_release_uuid: Mapped[str] = mapped_column(String, nullable=False)
    region: Mapped[str] = mapped_column(String, nullable=False)
    session_id: Mapped[str] = mapped_column(String, nullable=False)  # sessions.id
    stats: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    user_id: Mapped[int | None] = mapped_column(BigInteger)


class UsersDcsDAO(Base):
    __tablename__ = "users_dcs"
    __table_args__ = {"schema": "stats"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # region -> recent rtts
    dcs: Mapped[dict[str, list[float]] | None] = mapped_column(JSONB)
    user_id: Mapped[int | None] = mapped_column(BigInteger)
