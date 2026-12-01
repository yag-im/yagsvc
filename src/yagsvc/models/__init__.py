"""ORM models shared by all domains, one module per database schema.

Every table is mapped exactly once, so domains that share a table (e.g. ``games.releases`` is
written by ``port`` and read by ``app``) use the same model.
"""

from yagsvc.models.accounts import OAuthDAO, UserDAO
from yagsvc.models.base import Base
from yagsvc.models.cluster import NodeDAO
from yagsvc.models.games import AppCompanyDAO, AppDAO, AppPlatformDAO, AppReleaseDAO
from yagsvc.models.sessions import SessionDAO, SessionsLogDAO
from yagsvc.models.stats import UsersDcsDAO, WebRTCStatsLogsDAO

__all__ = [
    "AppCompanyDAO",
    "AppDAO",
    "AppPlatformDAO",
    "AppReleaseDAO",
    "Base",
    "NodeDAO",
    "OAuthDAO",
    "SessionDAO",
    "SessionsLogDAO",
    "UserDAO",
    "UsersDcsDAO",
    "WebRTCStatsLogsDAO",
]
