from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from policylens.schemas._base import Fraction, StrictModel
from policylens.schemas.evidence import Evidence, RejectedCandidate

CriterionStatus = Literal["MET", "NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT"]
# There is no DENY outcome, and there never will be (D-001). Do not add one.
Outcome = Literal["AUTO_APPROVE", "ESCALATE", "INSUFFICIENT_DOCUMENTATION"]


class CriterionResult(StrictModel):
    criterion_id: str
    status: CriterionStatus
    evidence: list[Evidence]
    rejected: list[RejectedCandidate] = Field(default_factory=list)

    @model_validator(mode="after")
    def _status_matches_evidence(self):
        for e in self.evidence:
            if e.criterion_id != self.criterion_id:
                raise ValueError(f"evidence for {e.criterion_id} filed under {self.criterion_id}")
        for r in self.rejected:
            if r.candidate.criterion_id != self.criterion_id:
                raise ValueError(f"rejected candidate for {r.candidate.criterion_id} misfiled")
        if self.status == "NOT_DOCUMENTED" and any(e.span_verified for e in self.evidence):
            raise ValueError("NOT_DOCUMENTED means no verified evidence (D-002)")
        supports, refutes = self._qualifying("SUPPORTS"), self._qualifying("REFUTES")
        # PLAN.md §5: qualifying evidence on both sides makes a criterion NEEDS_JUDGMENT.
        if self.status == "MET" and not (supports and not refutes):
            raise ValueError("MET needs a qualifying SUPPORTS span and no qualifying REFUTES")
        if self.status == "NOT_MET" and not (refutes and not supports):
            raise ValueError("NOT_MET needs a qualifying REFUTES span and no qualifying SUPPORTS")
        return self

    def _qualifying(self, stance: str) -> bool:
        return any(e.qualifies and e.stance == stance for e in self.evidence)


class ConfidenceComponents(StrictModel):
    """The structural signals confidence is built from; never a model's self-report (D-005)."""

    typed_fraction: Fraction
    retrieval_agreement: Fraction
    self_consistency: Fraction
    all_spans_verified: bool
    min_support_score: Fraction | None


class MissingItem(StrictModel):
    criterion_id: str
    description: str = Field(min_length=1)  # human-readable request for records


class Provenance(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    tree_version: str = Field(pattern=r"^v\d+$")
    tree_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    git_sha: str = Field(pattern=r"^[0-9a-f]{7,40}$")
    models: dict[str, str]  # role → pinned model ID
    prompt_versions: dict[str, str]
    created_at: datetime


class Decision(StrictModel):
    case_id: str
    outcome: Outcome
    criterion_results: list[CriterionResult]
    confidence: Fraction  # structural (D-005)
    confidence_components: ConfidenceComponents
    missing_documentation: list[MissingItem]
    provenance: Provenance
    # NOTE: there is no DENY outcome. Do not add one.

    @model_validator(mode="after")
    def _consistent(self):
        ids = [r.criterion_id for r in self.criterion_results]
        if len(ids) != len(set(ids)):
            raise ValueError("one result per criterion")
        if self.outcome == "INSUFFICIENT_DOCUMENTATION" and not self.missing_documentation:
            raise ValueError("INSUFFICIENT_DOCUMENTATION must list what is missing (D-002)")
        if self.outcome == "AUTO_APPROVE":
            if not any(r.status == "MET" for r in self.criterion_results):
                raise ValueError("AUTO_APPROVE needs at least one MET criterion")
            for r in self.criterion_results:
                if r.status == "MET" and any(
                    e.stance == "SUPPORTS" and not e.qualifies for e in r.evidence
                ):
                    raise ValueError(
                        f"AUTO_APPROVE: every SUPPORTS span of MET {r.criterion_id} must be "
                        "verified and ENTAILED"
                    )
        return self
