from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


class StrictModel(BaseModel):
    """Base for every contract model: unknown fields are an error, never silently dropped."""

    model_config = ConfigDict(extra="forbid")


def _not_bool(value):
    if isinstance(value, bool):
        raise ValueError("a score is a number, not a boolean")
    return value


# A probability-like number in [0, 1]. True and False are refused, though Python counts
# them as 1 and 0.
Fraction = Annotated[float, Field(ge=0.0, le=1.0), BeforeValidator(_not_bool)]
