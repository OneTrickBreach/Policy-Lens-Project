"""A9.1: a Decision maps to a PAS-shaped response, certified (A1) or pended (A4), and "not
certified" (A3) can never be emitted (D-001, D-051)."""

import json
from datetime import date
from typing import get_args

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from policylens.api import pas as mapping
from policylens.schemas import MissingItem, Outcome, PARequest, PasClaimResponse, ReviewAction
from tests.schemas import factories as f

CASE = PARequest(case_id="case-0001", patient_id="p-1", pool="silver", split="dev",
                 procedure="lumbar_spine_mri", requested_on=date(2026, 10, 1),
                 documents=[f.note_doc()], generator={"model": "test"})  # fmt: skip
STATUSES = ("MET", "NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT")
MISSING = MissingItem(criterion_id="C8.signed_order", description="The signed, dated order.")


def _result(status: str, cid: str):
    ev = {"MET": [f.evidence(cid)], "NOT_MET": [f.evidence(cid, stance="REFUTES")]}
    return f.result(status, ev=ev.get(status, []), cid=cid)


def _decision(outcome: str):
    if outcome == "ESCALATE":
        return f.decision(outcome, results=[f.result(), _result("NEEDS_JUDGMENT", "C4.rf_trauma"),
                                            _result("NOT_DOCUMENTED", "C5.rf_cancer")])  # fmt: skip
    if outcome == "INSUFFICIENT_DOCUMENTATION":
        return f.decision(outcome, missing=[MISSING])
    return f.decision(outcome)


def _codes(node) -> list[str]:
    """Every `code` value in the JSON, at any depth."""
    if isinstance(node, dict):
        return [v for k, v in node.items() if k == "code" and isinstance(v, str)] + [
            c for v in node.values() for c in _codes(v)
        ]
    if isinstance(node, list):
        return [c for v in node for c in _codes(v)]
    return []


def test_the_mapping_covers_every_outcome_with_certified_or_pended_only():
    assert set(mapping.ACTION) == set(get_args(Outcome)) == set(mapping.DISPOSITION)
    assert set(mapping.ACTION.values()) <= set(get_args(ReviewAction)) == {"A1", "A4"}


@pytest.mark.parametrize(
    ("outcome", "action"),
    [("AUTO_APPROVE", "A1"), ("ESCALATE", "A4"), ("INSUFFICIENT_DOCUMENTATION", "A4")],
)
def test_each_outcome_gets_its_review_action(outcome, action):
    r = mapping.to_claim_response(_decision(outcome), CASE)
    assert r.review_actions() == [action]
    assert r.disposition == mapping.DISPOSITION[outcome]
    assert r.processNote[0].text == mapping.NOTICE  # every response says it is decision support


@settings(max_examples=200, deadline=None)
@given(
    outcome=st.sampled_from(get_args(Outcome)),
    statuses=st.lists(st.sampled_from(STATUSES), min_size=1, max_size=6),
    requests=st.lists(st.text(min_size=1, max_size=40), max_size=3),
)
def test_no_decision_can_produce_not_certified(outcome, statuses, requests):
    # A3 is "not certified", a denial. Whatever the outcome, results and records requested,
    # the response holds only A1 or A4, and survives a round trip through the schema.
    if outcome == "AUTO_APPROVE":
        statuses = ["MET", *statuses]
    results = [_result(s, f"C{i}.leaf") for i, s in enumerate(statuses, 1)]
    missing = [MissingItem(criterion_id="C1.leaf", description=d) for d in requests]
    if outcome == "INSUFFICIENT_DOCUMENTATION" and not missing:
        missing = [MISSING]
    r = mapping.to_claim_response(f.decision(outcome, results=results, missing=missing), CASE)
    assert r.review_actions() == [mapping.ACTION[outcome]]
    data = mapping.as_json(r)
    assert "A3" not in _codes(data) and set(r.review_actions()) <= {"A1", "A4"}
    assert PasClaimResponse.model_validate(data) == r


def test_the_json_is_pas_shaped():
    data = mapping.as_json(mapping.to_claim_response(_decision("AUTO_APPROVE"), CASE))
    assert (data["resourceType"], data["status"], data["use"], data["outcome"]) == (
        "ClaimResponse", "active", "preauthorization", "complete")  # fmt: skip
    assert data["patient"] == {"reference": "Patient/p-1"}
    assert data["request"] == {"reference": "Claim/case-0001"}
    adjudication = data["item"][0]["adjudication"][0]
    assert adjudication["category"]["coding"][0]["code"] == "submitted"
    review = adjudication["extension"][0]
    assert review["url"].endswith("/StructureDefinition/extension-reviewAction")
    assert review["extension"][0]["valueCodeableConcept"]["coding"][0] == {
        "system": "https://codesystem.x12.org/005010/306", "code": "A1",
        "display": "Certified in total"}  # fmt: skip
    assert "null" not in json.dumps(data)  # unset fields are left out, as FHIR expects


def test_an_escalation_names_what_the_reviewer_must_look_at():
    notes = [n.text for n in mapping.to_claim_response(_decision("ESCALATE"), CASE).processNote]
    assert notes[1] == "For the reviewer: C4.rf_trauma (NEEDS_JUDGMENT)."
    assert "C5.rf_cancer" not in notes[1]  # not documented isn't a finding against (D-002)
    plain = f.decision("ESCALATE")  # e.g. stage 2 advisory (D-047): nothing for a person here
    assert "see the review report" in mapping.to_claim_response(plain, CASE).processNote[1].text


def test_records_requested_name_each_missing_item():
    other = MissingItem(criterion_id="C2.conservative", description="Physical therapy notes.")
    d = f.decision("INSUFFICIENT_DOCUMENTATION", missing=[MISSING, other])
    notes = mapping.to_claim_response(d, CASE).processNote
    assert [n.text for n in notes[1:]] == [
        "Records requested for C8.signed_order: The signed, dated order.",
        "Records requested for C2.conservative: Physical therapy notes.",
    ]
    assert [n.number for n in notes] == [1, 2, 3]


def test_a_decision_for_another_case_is_refused():
    other = CASE.model_copy(update={"case_id": "case-0002"})
    with pytest.raises(ValueError, match="not case-0002"):
        mapping.to_claim_response(_decision("AUTO_APPROVE"), other)


def test_the_command_writes_one_response_per_decision(tmp_path, capsys):
    decisions, cases, out = tmp_path / "d.jsonl", tmp_path / "c.jsonl", tmp_path / "r.jsonl"
    decisions.write_text("".join(_decision(o).model_dump_json() + "\n"
                                 for o in get_args(Outcome)), encoding="utf-8")  # fmt: skip
    cases.write_text(CASE.model_dump_json() + "\n", encoding="utf-8")
    args = ["--decisions", str(decisions), "--cases", str(cases), "--out", str(out)]
    assert mapping.main(args) == 0
    lines = out.read_text(encoding="utf-8").splitlines()
    actions = [PasClaimResponse.model_validate_json(x).review_actions() for x in lines]
    assert actions == [["A1"], ["A4"], ["A4"]]
    cases.write_text("", encoding="utf-8")  # a decision with no case is refused
    assert mapping.main(args) == 1 and "REFUSED" in capsys.readouterr().err
