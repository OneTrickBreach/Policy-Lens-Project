from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """Base for every contract model: unknown fields are an error, never silently dropped."""

    model_config = ConfigDict(extra="forbid")
