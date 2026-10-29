"""Evidence, CriterionResult and Decision invariants (PLAN.md §7.3, D-001, D-002)."""

import pytest
from pydantic import ValidationError

from policylens.schemas import EvidenceCandidate, MissingItem
from tests.schemas.factories import decision, evidence, result


def test_llm_candidates_are_loose_until_stage_1():
    c = EvidenceCandidate(criterion_id="C2", document_id="note:x:1", quote="PT", stance="SUPPORTS")
    assert c.start_char is None
    with pytest.raises(ValidationError):
        EvidenceCandidate(criterion_id="C2", document_id="d", quote="PT", stance="MAYBE")


def test_unchecked_means_no_score_and_no_verifier():
    Evidence = type(evidence())
    unchecked = evidence(verdict="UNCHECKED").model_dump()
    checked = evidence().model_dump()
    assert unchecked["support_score"] is None and unchecked["verifier"] is None
    for bad in (
        unchecked | {"support_score": 0.5},
        unchecked | {"verifier": "deberta"},
        checked | {"support_score": None},
        checked | {"verifier": None},
    ):
        with pytest.raises(ValidationError):
            Evidence.model_validate(bad)


def test_a_span_that_failed_stage_1_stays_unchecked():
    assert not evidence(verified=False, verdict="UNCHECKED").qualifies
    with pytest.raises(ValidationError):
        evidence(verified=False, verdict="ENTAILED")


@pytest.mark.parametrize("score", [-0.01, 1.01])
def test_scores_lie_in_the_unit_interval(score):
    with pytest.raises(ValidationError):
        evidence(score=score)


def test_met_needs_qualifying_support():
    assert result("MET").status == "MET"
    with pytest.raises(ValidationError):
        result("MET", ev=[evidence(verdict="NOT_ENTAILED")])
    with pytest.raises(ValidationError):
        result("MET", ev=[evidence(stance="REFUTES")])
    with pytest.raises(ValidationError):
        result("MET", ev=[])


def test_not_met_needs_qualifying_refutation():
    assert result("NOT_MET", ev=[evidence(stance="REFUTES")]).status == "NOT_MET"
    with pytest.raises(ValidationError):
        result("NOT_MET", ev=[evidence()])


def test_not_documented_is_not_not_met():
    # Silence in the chart is NOT_DOCUMENTED, with no verified evidence at all (D-002).
    assert result("NOT_DOCUMENTED", ev=[]).status == "NOT_DOCUMENTED"
    assert result("NOT_DOCUMENTED", ev=[evidence(verified=False, verdict="UNCHECKED")])
    with pytest.raises(ValidationError):
        result("NOT_DOCUMENTED", ev=[evidence(verdict="NOT_ENTAILED")])


def test_needs_judgment_may_be_empty():
    assert result("NEEDS_JUDGMENT", ev=[]).evidence == []


def test_evidence_is_filed_under_its_own_criterion():
    with pytest.raises(ValidationError):
        result("MET", ev=[evidence(cid="C1.red_flag")])


def test_auto_approve_needs_every_supporting_span_to_pass_both_stages():
    assert decision("AUTO_APPROVE").outcome == "AUTO_APPROVE"
    mixed = result("MET", ev=[evidence(), evidence(verdict="NOT_ENTAILED")])
    with pytest.raises(ValidationError, match="AUTO_APPROVE"):
        decision("AUTO_APPROVE", results=[mixed])
    assert decision("ESCALATE", results=[mixed]).outcome == "ESCALATE"


def test_insufficient_documentation_lists_what_is_missing():
    nd = result("NOT_DOCUMENTED", ev=[])
    with pytest.raises(ValidationError, match="missing"):
        decision("INSUFFICIENT_DOCUMENTATION", results=[nd])
    item = MissingItem(criterion_id="C2.conservative", description="Physical therapy records.")
    d = decision("INSUFFICIENT_DOCUMENTATION", results=[nd], missing=[item])
    assert d.missing_documentation == [item]


@pytest.mark.parametrize("outcome", ["DENY", "DENIED", "REJECT", "NOT_CERTIFIED"])
def test_there_is_no_denial_outcome(outcome):
    with pytest.raises(ValidationError):
        decision(outcome)


def test_confidence_lies_in_the_unit_interval():
    d = decision()
    with pytest.raises(ValidationError):
        type(d).model_validate(d.model_dump() | {"confidence": 1.5})


def test_one_result_per_criterion():
    with pytest.raises(ValidationError):
        decision(results=[result(), result()])


def test_decision_round_trips_through_json():
    d = decision()
    assert type(d).model_validate_json(d.model_dump_json()) == d


# ---- Found by the independent review (Oct 28) ---------------------------------------------


def test_evidence_on_both_sides_is_never_met_or_not_met():
    # PLAN.md §5: qualifying evidence on both sides makes a criterion NEEDS_JUDGMENT.
    both = [evidence(), evidence(stance="REFUTES")]
    with pytest.raises(ValidationError):
        result("MET", ev=both)
    with pytest.raises(ValidationError):
        result("NOT_MET", ev=both)
    assert result("NEEDS_JUDGMENT", ev=both).status == "NEEDS_JUDGMENT"


def test_auto_approve_needs_a_met_criterion():
    with pytest.raises(ValidationError, match="at least one MET"):
        decision("AUTO_APPROVE", results=[])
    with pytest.raises(ValidationError, match="at least one MET"):
        decision("AUTO_APPROVE", results=[result("NOT_MET", ev=[evidence(stance="REFUTES")])])


@pytest.mark.parametrize("score", [True, False])
def test_booleans_are_not_scores(score):
    with pytest.raises(ValidationError):
        evidence(score=score)
    d = decision()
    with pytest.raises(ValidationError):
        type(d).model_validate(d.model_dump() | {"confidence": score})


def test_provenance_versions_have_their_formats():
    d = decision().model_dump()
    for field, bad in (("schema_version", "one"), ("tree_version", "1")):
        broken = d | {"provenance": d["provenance"] | {field: bad}}
        with pytest.raises(ValidationError):
            type(decision()).model_validate(broken)
