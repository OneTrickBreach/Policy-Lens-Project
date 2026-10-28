from typing import Literal

from pydantic import model_validator

from policylens.schemas._base import StrictModel
from policylens.schemas.spans import SourceSpan

Stance = Literal["SUPPORTS", "REFUTES"]
SupportVerdict = Literal["ENTAILED", "NOT_ENTAILED", "CONTRADICTED", "UNCHECKED"]


class EvidenceCandidate(StrictModel):
    """The ONLY shape an LLM may emit. Nothing here is trusted until stage 1 checks it."""

    criterion_id: str
    document_id: str
    quote: str
    start_char: int | None = None  # model's claimed offsets, optional
    end_char: int | None = None
    stance: Stance


class Evidence(StrictModel):
    """Produced by the verifier, never by a model.

    `support_verdict` is judged against the claim the stance implies: the claim itself for
    SUPPORTS, its negation for REFUTES. ENTAILED means the span really does what its stance
    says (PLAN.md §7.3).
    """

    criterion_id: str
    span: SourceSpan
    stance: Stance
    span_verified: bool  # stage 1
    support_verdict: SupportVerdict
    support_score: float | None  # [0, 1]; None ⇔ UNCHECKED
    verifier: str | None  # stage-2 model ID that produced the verdict

    @property
    def qualifies(self) -> bool:
        """Passed both stages: verified at its offsets and ENTAILED."""
        return self.span_verified and self.support_verdict == "ENTAILED"

    @model_validator(mode="after")
    def _consistent(self):
        unchecked = self.support_verdict == "UNCHECKED"
        if unchecked != (self.support_score is None):
            raise ValueError("support_score is None exactly when the verdict is UNCHECKED")
        if unchecked != (self.verifier is None):
            raise ValueError("verifier is None exactly when the verdict is UNCHECKED")
        if not self.span_verified and not unchecked:
            raise ValueError("a span that failed stage 1 stays UNCHECKED")
        if self.support_score is not None and not 0.0 <= self.support_score <= 1.0:
            raise ValueError("support_score must lie in [0, 1]")
        return self


class RejectedCandidate(StrictModel):
    """Kept for audit and the failure taxonomy."""

    candidate: EvidenceCandidate
    reason: Literal["not_found", "offset_mismatch", "wrong_case", "duplicate"]
