"""Facts recomputed from a bundle (B6.1, cohort.py), on hand-built resources shaped like
Synthea's export: every fact the spec names comes from the resources alone."""

from datetime import date, timedelta

import pytest

from policylens.data.synthea import build_modules as m
from policylens.data.synthea import cohort

ONSET = date(2026, 1, 5)


def _coding(c):
    system = {"SNOMED-CT": "http://snomed.info/sct", "LOINC": "http://loinc.org",
              "RxNorm": "http://www.nlm.nih.gov/research/umls/rxnorm"}[c["system"]]  # fmt: skip
    return {"coding": [{"system": system, "code": c["code"], "display": c["display"]}]}


def _ts(d: date) -> str:
    return f"{d.isoformat()}T09:00:00-05:00"


def condition(rid, c, d, end=None):
    r = {"resourceType": "Condition", "id": rid, "code": _coding(c), "onsetDateTime": _ts(d)}
    if end:
        r["abatementDateTime"] = _ts(end)
    return r


def proc(rid, c, d, reason=None):
    r = {"resourceType": "Procedure", "id": rid, "code": _coding(c),
         "performedPeriod": {"start": _ts(d), "end": _ts(d)}}  # fmt: skip
    if reason:
        r["reasonReference"] = [{"reference": f"urn:uuid:{reason}", "display": "Low back pain"}]
    return r


def pain(rid, d, v):
    return {"resourceType": "Observation", "id": rid, "code": _coding(m.PAIN),
            "effectiveDateTime": _ts(d), "valueQuantity": {"value": v}}  # fmt: skip


def bundle(visits=0, gaps=(3, 4), pains=(7.0, 6.2), order_offset=60, extra=(), plan_open=False):
    res = [{"resourceType": "Patient", "id": "p1", "gender": "female", "birthDate": "1950-03-01"},
           condition("ep", m.LBP, ONSET)]  # fmt: skip
    d = ONSET + timedelta(days=3)
    days = []
    for i in range(visits):
        days.append(d)
        res.append(proc(f"v{i}", m.PT_VISIT, d, "ep"))
        d += timedelta(days=gaps[i % 2])
    if visits:
        period = {"start": _ts(days[0])}
        if not plan_open:
            period["end"] = _ts(days[-1])
        res.append({"resourceType": "CarePlan", "id": "cp",
                    "category": [{"coding": [{"code": "assess-plan"}]}, _coding(m.PT_CAREPLAN)],
                    "period": period, "addresses": [{"reference": "urn:uuid:ep"}]})  # fmt: skip
    order = ONSET + timedelta(days=order_offset)
    res.append(pain("o1", ONSET, pains[0]))
    for j, v in enumerate(pains[1:-1]):
        res.append(pain(f"om{j}", ONSET + timedelta(days=10 + j), v))
    res.append(pain("o2", order - timedelta(days=1), pains[-1]))
    res.append(proc("order", m.MRI_ORDER, order, "ep"))
    return res + list(extra)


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
