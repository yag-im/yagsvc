"""ORM models for the ``games`` schema."""

from typing import Any

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, String, Uuid
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from yagsvc.models.base import Base


class AppDAO(Base):
    __tablename__ = "games"
    __table_args__ = {"schema": "games"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    addl_artifacts: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    alternative_names: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    companies: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    esrb_rating: Mapped[int | None] = mapped_column(Integer)
    genres: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    igdb: Mapped[dict[str, Any]] = mapped_column(JSONB)
    long_descr: Mapped[str | None] = mapped_column(String)
    media_assets: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    name: Mapped[str] = mapped_column(String)
    platforms: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    refs: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    short_descr: Mapped[str | None] = mapped_column(String)
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(String))


class AppCompanyDAO(Base):
    __tablename__ = "companies"
    __table_args__ = {"schema": "games"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str | None] = mapped_column(String)


class AppPlatformDAO(Base):
    __tablename__ = "platforms"
    __table_args__ = {"schema": "games"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str | None] = mapped_column(String)
    abbreviation: Mapped[str | None] = mapped_column(String)
    alternative_name: Mapped[str | None] = mapped_column(String)
    slug: Mapped[str | None] = mapped_column(String)


class AppReleaseDAO(Base):
    __tablename__ = "releases"
    __table_args__ = {"schema": "games"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    app_reqs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    game: Mapped[AppDAO] = relationship(AppDAO)
    game_id: Mapped[int] = mapped_column(BigInteger, ForeignKey(AppDAO.id))
    companies: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    distro: Mapped[dict[str, Any]] = mapped_column(JSONB)
    is_visible: Mapped[bool | None] = mapped_column(Boolean)
    lang: Mapped[str | None] = mapped_column(String)
    media_assets: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    name: Mapped[str | None] = mapped_column(String)
    platform: Mapped[AppPlatformDAO] = relationship(AppPlatformDAO)
    platform_id: Mapped[int] = mapped_column(Integer, ForeignKey(AppPlatformDAO.id))
    runner: Mapped[dict[str, Any]] = mapped_column(JSONB)
    uuid: Mapped[str] = mapped_column(String)
    # legacy uuid; kept because it's a part of the app path in appstor for older releases
    uuidv4: Mapped[str | None] = mapped_column(Uuid(as_uuid=False))
    year_released: Mapped[int | None] = mapped_column(Integer)
