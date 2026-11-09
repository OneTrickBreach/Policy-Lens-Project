"""The PAS mapping (A9.1): a Decision as a Da Vinci PAS-shaped ClaimResponse (D-006, D-051).

    uv run python -m policylens.api.pas --decisions DECISIONS.jsonl --cases CASES.jsonl \\
        --out RESPONSES.jsonl

AUTO_APPROVE is certified (A1). ESCALATE and INSUFFICIENT_DOCUMENTATION are pended (A4): a
nurse reviews the first, and the second asks for the records it names. Nothing maps to "not
certified" (A3) or any other adverse action, and the schema can't hold one, so no response can
deny a request (D-001). Every response says it is decision support on a synthetic case.
"""

import argparse
import json
import sys
from pathlib import Path

from policylens.schemas import Decision, Outcome, PARequest, PasClaimResponse, ReviewAction, pas

ACTION: dict[Outcome, ReviewAction] = {
    "AUTO_APPROVE": "A1",
    "ESCALATE": "A4",
    "INSUFFICIENT_DOCUMENTATION": "A4",
}
DISPOSITION: dict[Outcome, str] = {  # in the storyboards' words (E6.4), as the review report
    "AUTO_APPROVE": "Certified: every rule on an approval path is met, by quotes that passed "
    "both checks.",
    "ESCALATE": "Pended: a nurse reviews this case and decides.",
    "INSUFFICIENT_DOCUMENTATION": "Pended: the office is asked for the records below; the case "
    "runs again when they arrive.",
}
NOTICE = (
    "Decision support only (PolicyLens): a recommendation on a synthetic case, not a coverage "
    "determination. Only a person decides against a request."
)
INSURER = "PolicyLens decision support (synthetic)"
IDENTIFIER_SYSTEM = "urn:trnorg:policylens"  # PAS: a scheme of urn:trnorg:<TRN03>
CLAIM_TYPE = "http://terminology.hl7.org/CodeSystem/claim-type"
FOR_A_PERSON = ("NOT_MET", "NEEDS_JUDGMENT")  # the statuses a reviewer must look at


def _notes(decision: Decision) -> list[str]:
    notes = [NOTICE]
    if decision.outcome == "ESCALATE":
        held = [f"{r.criterion_id} ({r.status})" for r in decision.criterion_results
                if r.status in FOR_A_PERSON]  # fmt: skip
        notes.append("For the reviewer: " + ("; ".join(held) if held else
                     "see the review report for why this case escalates") + ".")  # fmt: skip
    elif decision.outcome == "INSUFFICIENT_DOCUMENTATION":
        notes += [f"Records requested for {m.criterion_id}: {m.description}"
                  for m in decision.missing_documentation]  # fmt: skip
    return notes


def to_claim_response(decision: Decision, request: PARequest) -> PasClaimResponse:
    """The PAS-shaped response to one case's Decision. Refuses a Decision for another case."""
    if decision.case_id != request.case_id:
        raise ValueError(f"the decision is for {decision.case_id}, not {request.case_id}")
    action = ACTION[decision.outcome]
    review = {
        "url": pas.REVIEW_ACTION_URL,
        "extension": [{
            "url": pas.REVIEW_ACTION_CODE_URL,
            "valueCodeableConcept": {"coding": [{
                "system": pas.X12_306, "code": action,
                "display": pas.REVIEW_ACTION_LABELS[action]}]},
        }],
    }  # fmt: skip
    return PasClaimResponse.model_validate({
        "resourceType": "ClaimResponse",
        "identifier": [{"system": IDENTIFIER_SYSTEM, "value": decision.case_id}],
        "status": "active",
        "type": {"coding": [{"system": CLAIM_TYPE, "code": "professional"}]},
        "use": "preauthorization",
        "patient": {"reference": f"Patient/{request.patient_id}"},
        "created": decision.provenance.created_at,
        "insurer": {"display": INSURER},
        "request": {"reference": f"Claim/{decision.case_id}"},
        "outcome": "complete",  # the item says pended; PAS allows no `queued` (D-051)
        "disposition": DISPOSITION[decision.outcome],
        "item": [{"itemSequence": 1, "adjudication": [{
            "extension": [review],
            "category": {"coding": [{"system": pas.ADJUDICATION, "code": "submitted"}]},
        }]}],
        "processNote": [{"number": i, "type": "display", "text": t}
                        for i, t in enumerate(_notes(decision), 1)],
    })  # fmt: skip


def as_json(response: PasClaimResponse) -> dict:
    """The response as FHIR JSON: unset fields left out, as FHIR expects."""
    return response.model_dump(mode="json", exclude_none=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--decisions", type=Path, required=True, help="Decision JSONL")
    p.add_argument("--cases", type=Path, required=True, help="PARequest JSONL")
    p.add_argument("--out", type=Path, required=True, help="one PAS-shaped response per line")
    a = p.parse_args(argv)
    cases = {c.case_id: c for c in (PARequest.model_validate_json(x) for x in
             a.cases.read_text(encoding="utf-8").splitlines() if x.strip())}  # fmt: skip
    lines, missing = [], []
    for x in a.decisions.read_text(encoding="utf-8").splitlines():
        if not x.strip():
            continue
        d = Decision.model_validate_json(x)
        if d.case_id not in cases:
            missing.append(d.case_id)
            continue
        lines.append(json.dumps(as_json(to_claim_response(d, cases[d.case_id])), sort_keys=True))
    if missing:
        print(f"REFUSED: no case for {len(missing)} decisions, e.g. {missing[0]}", file=sys.stderr)
        return 1
    a.out.write_text("".join(f"{x}\n" for x in lines), encoding="utf-8", newline="\n")
    print(f"wrote {len(lines)} responses to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
