"""ORM models for the ``accounts`` schema."""

import datetime as dt
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from yagsvc.models.base import Base


class UserDAO(Base):
    """A user account."""

    __tablename__ = "users"
    __table_args__ = {"schema": "accounts"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    tz: Mapped[str] = mapped_column(Text, server_default="UTC")
    apps_lib: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    dob: Mapped[dt.date] = mapped_column(Date, server_default=func.current_date())
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="TRUE")


# unique constraint on provider_user_id alone, as created by Flask-Dance's OAuthConsumerMixin
OAUTH_PROVIDER_USER_ID_KEY = "flask_dance_oauth_provider_user_id_key"


class OAuthDAO(Base):
    """An OAuth provider account linked to a user (table layout inherited from Flask-Dance)."""

    __tablename__ = "flask_dance_oauth"
    __table_args__ = {"schema": "accounts"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)  # naive UTC
    token: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    provider_user_id: Mapped[str | None] = mapped_column(String(256), unique=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("accounts.users.id"))

    user: Mapped[UserDAO | None] = relationship()
