"""Facts recomputed from a bundle (B6.1, cohort.py), on hand-built resources shaped like
Synthea's export: every fact the spec names comes from the resources alone."""

import json
from datetime import date, timedelta

import pytest

from policylens import config
from policylens.data.synthea import build_modules as m
from policylens.data.synthea import cohort
from tests.fixtures.synthea_bundle import ONSET, bundle, condition, proc


def test_bucket_weeks_and_response_from_resources():
    f = cohort.facts(bundle(visits=11))  # 10 gaps alternating 3, 4: 35 days = 5 weeks
    assert f.pt_course.weeks == 5 and f.care_bucket == "w4_6"
    assert f.response == "no_response" and f.branch == "uncomplicated"
    assert f.requested_on == ONSET + timedelta(days=60)


@pytest.mark.parametrize(("pains", "expected"), [
    ((7, 6), "no_response"), ((7, 5), "no_response"), ((7, 4), "partial"), ((7, 2), "resolved"),
    ((7, 1.6, 6), "resolved_recurred")])  # fmt: skip
def test_response_bands(pains, expected):
    assert cohort.facts(bundle(visits=4, pains=pains)).response == expected


def test_no_care_has_no_bucket_or_response():
    f = cohort.facts(bundle(visits=0))
    assert f.care_bucket == "none" and f.response is None and f.pt_course is None


def test_red_flag_types_and_osteoporosis_needs_a_fall():
    hist = condition("c", m.CANCER_HISTORY, date(2024, 2, 1))
    assert cohort.facts(bundle(extra=[hist])).red_flags == ["cancer"]
    osteo = condition("o", m.OSTEOPOROSIS, date(2024, 2, 1))
    assert cohort.facts(bundle(extra=[osteo])).red_flags == []  # osteoporosis alone: no flag
    fall = condition("f", m.FALL, ONSET)
    assert cohort.facts(bundle(extra=[osteo, fall])).red_flags == ["trauma_osteoporosis"]
    old_fall = condition("f", m.FALL, date(2024, 5, 1))  # a background minor fall
    f = cohort.facts(bundle(extra=[old_fall]))
    assert f.red_flags == [] and f.minor_fall


def test_pt_for_another_reason_is_not_the_episodes_care():
    other = proc("x", m.PT_VISIT, ONSET + timedelta(days=5))
    other["reasonReference"] = [{"reference": "urn:uuid:shoulder", "display": "Shoulder"}]
    f = cohort.facts(bundle(visits=2, extra=[other]))
    assert len(f.pt_course.visits) == 2
    assert [c.reason for c in f.other_pt_courses] == ["Shoulder"]


def test_order_during_care_is_an_open_care_plan():
    assert cohort.facts(bundle(visits=2, plan_open=True, order_offset=8)).order_during_care
    assert not cohort.facts(bundle(visits=2)).order_during_care


def test_module_bugs_raise():
    with pytest.raises(cohort.CohortError, match="MRI orders"):
        cohort.facts([r for r in bundle() if r.get("id") != "order"])
    early = bundle()
    early[1] = condition("ep", m.LBP, date(2025, 1, 1))  # before ONSET_START
    with pytest.raises(cohort.CohortError, match="episodes"):
        cohort.facts(early)


def test_summary_flags_a_rate_off_target():
    fs = [cohort.facts(bundle(visits=11)) for _ in range(200)]  # every one w4_6, no red flags
    s = cohort.summarize(fs)
    rows = {r["rate"]: r for r in s["rates"]}
    assert not rows["red_flag_branch"]["ok"] and not s["passed"]
    assert rows["care_w4_6"]["successes"] == 200


def test_episode_care_linked_to_an_earlier_episode_is_still_this_episodes_care():
    # Synthea can attach this episode's PT to an earlier, resolved LBP condition. The care is
    # still this episode's: it is dated within it (blocker 1 of the Phase 1 review).
    res = bundle(visits=11)
    old = condition("old", m.LBP, date(2023, 6, 1), end=date(2023, 8, 1))
    for r in res:
        if r.get("reasonReference"):
            r["reasonReference"] = [{"reference": "urn:uuid:old", "display": "Low back pain"}]
        if r["resourceType"] == "CarePlan":
            r["addresses"] = [{"reference": "urn:uuid:old"}]
    f = cohort.facts([*res, old])
    assert f.pt_course is not None and len(f.pt_course.visits) == 11
    assert f.care_bucket == "w4_6" and f.earlier_back_episode


COHORT_FACTS = config.DATA_DIR / "synthea" / "output" / "facts.jsonl"


@pytest.mark.skipif(not COHORT_FACTS.exists(), reason="no generated cohort")
def test_no_episode_pt_visit_is_left_without_a_course():
    rows = [json.loads(x) for x in COHORT_FACTS.read_text("utf-8").splitlines()]
    for row in rows:
        res = cohort.load(COHORT_FACTS.parent / row["bundle"])
        f = cohort.facts(res)
        in_window = [r for r in res if r["resourceType"] == "Procedure"
                     and r["code"]["coding"][0]["code"] == m.PT_VISIT["code"]
                     and f.onset <= date.fromisoformat(r["performedPeriod"]["start"][:10])
                     <= f.requested_on]  # fmt: skip
        assert (f.pt_course is not None) == bool(in_window), row["patient_id"]
        if in_window:
            assert len(f.pt_course.visits) == len(in_window), row["patient_id"]
