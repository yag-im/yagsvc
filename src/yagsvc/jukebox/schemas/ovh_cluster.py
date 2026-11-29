"""OVH cluster API models."""

from pydantic import BaseModel

from yagsvc.jukebox.ovh_defs import OvhNodeFlavor
from yagsvc.jukebox.schemas.base import ResponseModel
from yagsvc.jukebox.schemas.container import DcRegion


class CreateCloudInstanceRequestDTO(BaseModel):
    flavor: OvhNodeFlavor
    image: str
    name: str
    region: DcRegion


class CreateCloudInstanceResponseDTO(ResponseModel):
    id: str
