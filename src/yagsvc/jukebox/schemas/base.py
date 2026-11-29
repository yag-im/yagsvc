"""Base classes for jukebox API models."""

from pydantic import BaseModel, ConfigDict


class ResponseModel(BaseModel):
    """Base for models returned by the API.

    Fields with defaults are always serialized, so mark them as required in the OpenAPI (output) schema;
    otherwise generated clients type them as optional/unset.
    """

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
