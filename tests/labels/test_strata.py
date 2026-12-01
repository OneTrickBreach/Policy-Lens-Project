"""B11.1's strata on hand-written documents only, never real case text."""

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from policylens.labels import strata
from policylens.schemas import Document, PARequest
from policylens.schemas.manifest import PlantedSpan

RUN = Path(__file__).resolve().parents[2] / "evals/results/2026-11-26-b11.1-stratified-dev-test"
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


# The results deck's slide 4 (Nov 24), per group: pairs, cases, then caught by baseline,
# classical, deep and foundation, each out of the pairs.
SLIDE_4 = {
    ("age band", "65+"): (25, 22, 24, 24, 18, 18),
    ("age band", "under 65"): (10, 7, 10, 10, 5, 3),
    ("sex", "female"): (21, 18, 21, 21, 12, 10),
    ("sex", "male"): (14, 11, 13, 13, 11, 11),
    ("red flag (gold)", "absent"): (27, 22, 26, 26, 18, 18),
    ("red flag (gold)", "present"): (8, 7, 8, 8, 5, 3),
    ("evidence location", "note (pcp_visit)"): (31, 26, 31, 30, 19, 17),
    ("evidence location", "note (pt_progress_note)"): (4, 4, 3, 4, 4, 4),
}


def test_the_logged_slice_tables_are_slide_4():
    by = json.loads((RUN / "metrics.json").read_text(encoding="utf-8"))["slice_catch_rate"]["by"]
    for (factor, group), (pairs, cases, *caught) in SLIDE_4.items():
        x = by[factor][group]
        assert (x["pairs"], x["cases"], x["small"]) == (pairs, cases, pairs < strata.SMALL)
        got = [x["rows"][r]["successes"] for r in ("baseline", "classical", "deep", "foundation")]
        assert got == caught, (factor, group)
    assert sum(len(by[f]) for f in {f for f, _ in SLIDE_4}) == len(SLIDE_4)


def test_a_near_miss_span_is_named_by_stance_role_and_family():
    case = _case()
    text = case.documents[0].text
    advice = _span(case, "Advised to stay active.")
    planted = [PlantedSpan(span=advice, role="REFUTING", injection="NEAR_MISS",
                           template_id="NM-CONS-13")]  # fmt: skip
    assert strata.span_matches(advice, planted, text) == planted
    assert strata.near_miss_kind(advice, "REFUTES", planted, text) == (
        "REFUTES, planted REFUTING, CONS F-ADVICE"
    )


def test_the_second_run_keeps_every_earlier_table_and_adds_the_deployed_seed():
    r2 = RUN.with_name("2026-12-01-b11.1-stratified-dev-test-r2")
    old, new = (json.loads((d / "metrics.json").read_text(encoding="utf-8")) for d in (RUN, r2))
    for name, t in old.items():
        assert new[name]["overall"] == t["overall"]
        assert {f: new[name]["by"][f] for f in t["by"]} == t["by"], name
    fam = new["slice_catch_rate"]["deep_seeds"]["by"]["template family"]
    caught = {g: (x["rows"]["s20261030"]["successes"], x["pairs"]) for g, x in fam.items()}
    assert caught.pop("TX F-NOPLAN") == (3, 13)
    assert all(k == n for k, n in caught.values()) and sum(n for _, n in caught.values()) == 22
