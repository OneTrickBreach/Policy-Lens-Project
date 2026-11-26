"""B11.1's strata on hand-written documents only, never real case text."""

from datetime import date
from types import SimpleNamespace

import pytest

from policylens.labels import strata
from policylens.schemas import Document, PARequest
from policylens.schemas.manifest import PlantedSpan

CID = "lbp-strata0001"
NOTE = "Advised to stay active. Finished six weeks of PT with no change.\n"


def _case(patient="Patient: 70-year-old female.\n"):
    docs = [Document.build(kind="note", owner_id=f"{CID}-note-visit", text=NOTE,
                           source="pcp_visit", case_id=CID),
            Document.build(kind="note", owner_id=f"{CID}-order", text="Clinical question: x.\n",
                           source="imaging_order", case_id=CID),
            Document.build(kind="fhir_resource", owner_id=f"{CID}-Patient-1", text=patient,
                           source="Patient/1", case_id=CID, renderer_version="2")]  # fmt: skip
    return PARequest(case_id=CID, patient_id="p-strata", pool="gold", split="dev",
                     procedure="lumbar_spine_mri", requested_on=date(2026, 11, 1), documents=docs,
                     generator={"model": "m", "prompt_version": "notes-v6"})  # fmt: skip


def _span(case, quote):
    doc = case.documents[0]
    s = doc.text.index(quote)
    return doc.span(s, s + len(quote))


def test_age_and_sex_come_from_the_patient_line():
    assert strata.age_sex(_case()) == (70, "female")
    assert strata.age_band(65) == "65+"
    assert strata.age_band(64) == "under 65"
    with pytest.raises(ValueError, match="age and sex"):
        strata.age_sex(_case("Patient: unknown.\n"))


def test_red_flag_is_met_over_doubtful_over_absent():
    def labels(*statuses):
        pairs = zip(strata.RED_FLAGS, statuses, strict=True)
        return {(CID, leaf): SimpleNamespace(status=s) for leaf, s in pairs}

    assert strata.red_flag(labels("NOT_MET", "NEEDS_JUDGMENT", "MET"), CID) == "present"
    assert strata.red_flag(labels("NOT_MET", "NEEDS_JUDGMENT", "NOT_DOCUMENTED"), CID) == "doubtful"
    assert strata.red_flag(labels("NOT_MET", "NOT_DOCUMENTED", "NOT_DOCUMENTED"), CID) == "absent"


def test_location_names_the_record_the_order_and_the_note_kind():
    case = _case()
    note, order, patient = (d.document_id for d in case.documents)
    assert strata.location(case, note) == "note (pcp_visit)"
    assert strata.location(case, order) == "MRI order"
    assert strata.location(case, patient) == "rendered record"


def test_a_gold_span_takes_the_injection_of_the_planted_span_it_matches():
    case = _case()
    text = case.documents[0].text
    advice = _span(case, "Advised to stay active.")
    pt = _span(case, "Finished six weeks of PT with no change.")
    planted = [PlantedSpan(span=advice, role="NEAR_MISS", injection="NEAR_MISS",
                           template_id="NM-CONS-13"),
               PlantedSpan(span=pt, role="SUPPORTING", injection="NONE",
                           template_id=None)]  # fmt: skip
    assert strata.span_difficulty(advice, planted, text) == "NEAR_MISS"
    assert strata.span_difficulty(_span(case, "Finished six weeks of PT"), planted, text) == "NONE"
    assert strata.span_difficulty(pt, planted[:1], text) == strata.UNPLANTED
    assert strata.near_miss_difficulty(planted[0]) == {
        "injection": "NEAR_MISS",
        "template family": "CONS F-ADVICE",
    }


def test_a_table_counts_pairs_and_cases_and_marks_small_groups():
    items = ([{"case_id": f"c{i}", "sex": "female", "hit": {"a": i % 2 == 0}} for i in range(10)]
             + [{"case_id": "m1", "sex": "male", "hit": {"a": True}}] * 3)  # fmt: skip
    t = strata.table(items, "sex", ["a"], lambda it, r: it["hit"][r])
    assert (t["female"]["pairs"], t["female"]["cases"], t["female"]["small"]) == (10, 10, False)
    assert (t["male"]["pairs"], t["male"]["cases"], t["male"]["small"]) == (3, 1, True)
    assert (t["female"]["rows"]["a"]["successes"], t["female"]["rows"]["a"]["n"]) == (5, 10)
    assert t["male"]["rows"]["a"]["point"] == 1.0
