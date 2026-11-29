"""Aggregation of all domain routers, each tagged with its domain in OpenAPI."""

from fastapi import APIRouter

from yagsvc.account.api import router as account_router
from yagsvc.app.api import router as app_router
from yagsvc.jukebox.api import router as jukebox_router
from yagsvc.port.api import router as port_router
from yagsvc.session.api import router as session_router

# domain -> (router, path prefix); domains whose routes are already named after their resources (/apps, /ports,
# /sessions, /users) need no prefix
DOMAIN_ROUTERS: dict[str, tuple[APIRouter, str]] = {
    "account": (account_router, ""),
    "app": (app_router, ""),
    "jukebox": (jukebox_router, "/jukebox"),
    "port": (port_router, ""),
    "session": (session_router, ""),
}

api_router = APIRouter()
for _name, (_router, _prefix) in DOMAIN_ROUTERS.items():
    api_router.include_router(_router, prefix=_prefix, tags=[_name])
