"""Cluster state/usage API models."""

from datetime import datetime

from pydantic import BaseModel

from yagsvc.jukebox.container import (
    Container,
    ContainerRunSpecs,
    ContainerStats,
)
from yagsvc.jukebox.node import Node
from yagsvc.jukebox.schemas.base import ResponseModel


class ClusterUsageResponseDTO(ResponseModel):
    class RegionUsage(ResponseModel):
        region: str
        usage: float

    regions: list[RegionUsage]


class ContainerDTO(ResponseModel):
    id: str
    status: str
    specs: ContainerRunSpecs
    created: datetime
    stats: ContainerStats | None = None  # only for running containers when stats collection is enabled

    @classmethod
    def from_container(cls, c: Container) -> ContainerDTO:
        created = getattr(c, "created", None)
        if created is None:
            raise ValueError(f"container {c.id} has no creation time")
        return cls(
            id=c.id,
            status=c.status,
            specs=c.specs,
            created=created,
            stats=getattr(c, "stats", None),
        )


class NodeDTO(ResponseModel):
    id: str
    region: str
    flavor: str
    hw_specs: Node.NodeHwSpecs
    created_ts: datetime
    cpu_usage_total: float
    memory_usage_total: float
    containers: list[ContainerDTO]

    @classmethod
    def from_node(cls, n: Node) -> NodeDTO:
        return cls(
            id=n.id,
            region=str(n.region),
            flavor=str(n.flavor),
            hw_specs=n.hw_specs,
            created_ts=n.created_ts,
            cpu_usage_total=n.cpu_usage_total,
            memory_usage_total=n.memory_usage_total,
            containers=[ContainerDTO.from_container(c) for c in n.containers.values()],
        )


class ClusterStateResponseDTO(ResponseModel):
    nodes: list[NodeDTO]


class PullContainerImageRequestDTO(BaseModel):
    repository: str
    tag: str
