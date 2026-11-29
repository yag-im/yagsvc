"""Jukebox cluster state: registered nodes and the containers running on them."""

import asyncio
import logging
import uuid

from sqlalchemy.orm import Session

from yagsvc.jukebox.container import Container
from yagsvc.jukebox.errors import docker_errors
from yagsvc.jukebox.node import Node
from yagsvc.jukebox.ovh_defs import NodeServiceType
from yagsvc.jukebox.schemas.container import DcRegion
from yagsvc.models.cluster import NodeDAO
from yagsvc.session.repository import get_sessions
from yagsvc.session.schemas import SessionDC

log = logging.getLogger(__name__)


def _get_jukebox_node_rows(db: Session, region: DcRegion | None = None) -> list[NodeDAO]:
    query = db.query(NodeDAO).filter_by(service_type=NodeServiceType.JUKEBOX.value)
    if region is not None:
        query = query.filter_by(region=region.value)
    return query.all()


def get_jukebox_nodes(
    db: Session, region: DcRegion | None = None, init_containers_from_sessions: bool = False
) -> list[Node]:
    """Returns jukebox nodes (optionally of a single region) without calling their docker daemons.

    With ``init_containers_from_sessions`` node containers are derived from the active sessions, which is much
    cheaper than calling every docker daemon (see :func:`get_jukebox_nodes_update`).
    """
    rows = _get_jukebox_node_rows(db, region)
    if not init_containers_from_sessions:
        return [Node.from_node_dao(row, do_update=False) for row in rows]
    sessions_by_node_id: dict[str, list[SessionDC]] = {}
    for s in get_sessions(db):
        if s.container is None:
            continue  # session created but not started yet, so no container assigned
        sessions_by_node_id.setdefault(s.container.node_id, []).append(s)
    nodes = []
    for row in rows:
        node = Node.from_node_dao(row, do_update=False)
        node_sessions = sessions_by_node_id.get(node.id, [])
        node.containers = {
            s.container.id: Container.from_sessiondc(s) for s in node_sessions if s.container is not None
        }
        nodes.append(node)
    return nodes


async def get_jukebox_nodes_update(db: Session, region: DcRegion | None = None) -> list[Node]:
    """Returns jukebox nodes with their state fetched directly from the docker daemons."""
    rows = await asyncio.to_thread(_get_jukebox_node_rows, db, region)
    with docker_errors():
        return list(await asyncio.gather(*[asyncio.to_thread(Node.from_node_dao, row, True) for row in rows]))


def get_jukebox_node(
    db: Session, node_id: str, init_containers_from_sessions: bool = False, do_update: bool = False
) -> Node | None:
    # nodes.uuid is a postgres UUID column: querying with a malformed id raises DataError instead of finding nothing
    try:
        node_uuid = str(uuid.UUID(node_id))
    except ValueError:
        return None
    row = db.query(NodeDAO).filter_by(uuid=node_uuid).first()
    if row is None:
        return None
    node = Node.from_node_dao(row, do_update=do_update)
    if not do_update and init_containers_from_sessions:
        node.containers = {
            s.container.id: Container.from_sessiondc(s) for s in get_sessions(db, node_id=node_id) if s.container
        }
    return node
