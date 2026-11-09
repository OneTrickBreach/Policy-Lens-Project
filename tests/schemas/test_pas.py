"""The PAS-shaped response (A9.1, D-006): only A1 and A4 can exist, and the PAS profile's fixed
values hold. The mapping from a Decision is tested in tests/api/test_pas.py."""

import copy
from typing import get_args

import pytest
from pydantic import ValidationError

from policylens.schemas import PasClaimResponse, ReviewAction, pas


def _response(code: str = "A1") -> dict:
    return {
        "resourceType": "ClaimResponse",
        "identifier": [{"system": "urn:trnorg:policylens", "value": "case-0001"}],
        "status": "active",
        "type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/claim-type",
                             "code": "professional"}]},
        "use": "preauthorization",
        "patient": {"reference": "Patient/p-1"},
        "created": "2026-10-28T12:00:00",
        "insurer": {"display": "PolicyLens decision support (synthetic)"},
        "request": {"reference": "Claim/case-0001"},
        "outcome": "complete",
        "disposition": "Certified.",
        "item": [{"itemSequence": 1, "adjudication": [{
            "extension": [{"url": pas.REVIEW_ACTION_URL, "extension": [{
                "url": pas.REVIEW_ACTION_CODE_URL,
                "valueCodeableConcept": {"coding": [{"system": pas.X12_306, "code": code,
                                                     "display": "Certified in total"}]}}]}],
            "category": {"coding": [{"system": pas.ADJUDICATION, "code": "submitted"}]}}]}],
        "processNote": [{"number": 1, "type": "display", "text": "Decision support only."}],
    }  # fmt: skip


def test_the_review_actions_are_exactly_certified_and_pended():
    assert get_args(ReviewAction) == ("A1", "A4")
    assert set(pas.REVIEW_ACTION_LABELS) == {"A1", "A4"}


@pytest.mark.parametrize("code", ["A3", "A2", "A6", "C", "CT", "NA", "a1", ""])
def test_any_other_review_action_is_refused(code):
    # A3 is "not certified": a denial (D-001). The others aren't ours to emit either.
    with pytest.raises(ValidationError):
        PasClaimResponse.model_validate(_response(code))
    with pytest.raises(ValidationError):
        pas.ReviewActionCoding(system=pas.X12_306, code=code, display="x")


def test_a_valid_response_round_trips_through_json():
    r = PasClaimResponse.model_validate(_response("A4"))
    assert r.review_actions() == ["A4"]
    assert PasClaimResponse.model_validate_json(r.model_dump_json()) == r


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (("status",), "cancelled"),
        (("use",), "claim"),
        (("outcome",), "queued"),  # not in the PAS profile's value set
        (("resourceType",), "Claim"),
        (("item", 0, "adjudication", 0, "category", "coding", 0, "code"), "benefit"),
        (("item", 0, "adjudication", 0, "extension", 0, "url"), "http://example.org/x"),
    ],
)
def test_the_pas_profiles_fixed_values_hold(path, bad):
    data = copy.deepcopy(_response())
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = bad
    with pytest.raises(ValidationError):
        PasClaimResponse.model_validate(data)


def test_an_item_carries_exactly_one_review_action():
    data = _response()
    ext = data["item"][0]["adjudication"][0]["extension"]
    ext.append(copy.deepcopy(ext[0]))
    with pytest.raises(ValidationError):
        PasClaimResponse.model_validate(data)
    with pytest.raises(ValidationError):
        PasClaimResponse.model_validate({**_response(), "item": []})
