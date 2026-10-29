from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from policylens.schemas._base import StrictModel
from policylens.schemas.evidence import Stance
from policylens.schemas.results import CriterionStatus
from policylens.schemas.spans import SourceSpan


class LabeledSpan(StrictModel):
    span: SourceSpan
    stance: Stance
    support: Literal["ENTAILED", "NOT_ENTAILED", "CONTRADICTED"]


class GoldLabel(StrictModel):
    """Criterion-level ONLY; there is no case-level field (D-007). Case outcomes are derived
    from these labels and the tree by eval/derive.py."""

    case_id: str
    criterion_id: str
    status: CriterionStatus
    evidence: list[LabeledSpan]
    annotator: str = Field(min_length=1)
    labeled_on: date
    adjudicated: bool = False
    adjudicator: str | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _adjudication(self):
        if self.adjudicated != bool(self.adjudicator):
            raise ValueError("an adjudicated label names its adjudicator, and only then")
        return self
