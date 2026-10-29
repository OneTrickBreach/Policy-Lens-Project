from typing import Literal

from pydantic import StrictInt, model_validator

from policylens.schemas._base import StrictModel
from policylens.schemas.spans import SourceSpan

Injection = Literal["NONE", "NEGATION", "VAGUE_DURATION", "CONTRADICTION", "BURIED", "NEAR_MISS"]


class PlantedSpan(StrictModel):
    span: SourceSpan
    role: Literal["SUPPORTING", "REFUTING", "NEAR_MISS", "DISTRACTOR"]
    injection: Injection
    template_id: str | None  # near-miss template, for template-disjoint splits

    @model_validator(mode="after")
    def _near_misses_name_their_template(self):
        if "NEAR_MISS" in (self.role, self.injection) and not self.template_id:
            raise ValueError("every near-miss has a template_id (PLAN.md §9.3)")
        return self


class ManifestCriterion(StrictModel):
    criterion_id: str
    intended_status: Literal["MET", "NOT_MET", "NOT_DOCUMENTED"]
    planted: list[PlantedSpan]


class InjectionManifest(StrictModel):
    """What the generator planted in one case. Silver labels are derived from it."""

    case_id: str
    generator_model: str
    prompt_version: str
    seed: StrictInt
    criteria: list[ManifestCriterion]

    @model_validator(mode="after")
    def _one_entry_per_criterion(self):
        ids = [c.criterion_id for c in self.criteria]
        if len(ids) != len(set(ids)):
            raise ValueError("one manifest entry per criterion")
        return self
