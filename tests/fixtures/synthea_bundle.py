"""Hand-built patient resources shaped like Synthea v4's FHIR export (B6.1, B6.2 tests).

Synthetic and written for tests; never reported. `bundle()` gives one LBP episode with an
optional PT course, pain scores and the MRI order; `extra` adds anything else.
"""

import copy
from datetime import date, timedelta

from policylens.data.synthea import build_modules as m

ONSET = date(2026, 1, 5)
SYSTEMS = {"SNOMED-CT": "http://snomed.info/sct", "LOINC": "http://loinc.org",
           "RxNorm": "http://www.nlm.nih.gov/research/umls/rxnorm"}  # fmt: skip


def coding(c: dict) -> dict:
    return {"coding": [{"system": SYSTEMS[c["system"]], "code": c["code"],
                        "display": c["display"]}], "text": c["display"]}  # fmt: skip


def ts(d: date) -> str:
    return f"{d.isoformat()}T09:00:00-05:00"


def ref(rid: str, display: str | None = None) -> list[dict]:
    r = {"reference": f"urn:uuid:{rid}"}
    if display:
        r["display"] = display
    return [r]


def condition(rid, c, d, end=None):
    r = {"resourceType": "Condition", "id": rid, "code": coding(c), "onsetDateTime": ts(d)}
    if end:
        r["abatementDateTime"] = ts(end)
    return r


def proc(rid, c, d, reason=None, reason_display="Low back pain"):
    r = {"resourceType": "Procedure", "id": rid, "code": coding(c),
         "performedPeriod": {"start": ts(d), "end": ts(d)}}  # fmt: skip
    if reason:
        r["reasonReference"] = ref(reason, reason_display)
    return r


def pain(rid, d, v):
    return {"resourceType": "Observation", "id": rid, "code": coding(m.PAIN),
            "effectiveDateTime": ts(d), "valueQuantity": {"value": v}}  # fmt: skip


TAKE_AS_NEEDED = {"asNeededBoolean": True}
TWICE_DAILY = {
    "asNeededBoolean": False,
    "timing": {"repeat": {"frequency": 2, "period": 1.0, "periodUnit": "d"}},
}


def med(rid, c, d, reason=None, as_needed=False):
    r = {
        "resourceType": "MedicationRequest",
        "id": rid,
        "status": "completed",
        "medicationCodeableConcept": coding(c),
        "authoredOn": ts(d),
        "dosageInstruction": [copy.deepcopy(TAKE_AS_NEEDED if as_needed else TWICE_DAILY)],
    }
    if reason:
        r["reasonReference"] = ref(reason, "Low back pain")
    return r


def careplan(rid, c, start, end, addresses, activities=()):
    period = {"start": ts(start)}
    if end:
        period["end"] = ts(end)
    return {"resourceType": "CarePlan", "id": rid,
            "category": [{"coding": [{"code": "assess-plan"}]}, coding(c)], "period": period,
            "addresses": ref(addresses),
            "activity": [{"detail": {"code": coding(a)}} for a in activities]}  # fmt: skip


def patient(gender="female", birth="1950-03-01"):
    return {"resourceType": "Patient", "id": "p1", "gender": gender, "birthDate": birth,
            "name": [{"given": ["Testy"], "family": "Fixturesson"}],
            "address": [{"line": ["1 Fixture Lane"], "city": "Testville"}]}  # fmt: skip


def bundle(visits=0, gaps=(3, 4), pains=(7.0, 6.2), order_offset=60, extra=(), plan_open=False,
           start_offset=3):  # fmt: skip
    res = [patient(), condition("ep", m.LBP, ONSET)]
    d = ONSET + timedelta(days=start_offset)
    days = []
    for i in range(visits):
        days.append(d)
        res.append(proc(f"v{i:02d}", m.PT_VISIT, d, "ep"))
        d += timedelta(days=gaps[i % len(gaps)])
    if visits:
        res.append(careplan("cp", m.PT_CAREPLAN, days[0], None if plan_open else days[-1], "ep",
                            (m.PT_VISIT, m.HOME_EXERCISE)))  # fmt: skip
    order = ONSET + timedelta(days=order_offset)
    res.append(pain("o1", ONSET, pains[0]))
    for j, v in enumerate(pains[1:-1]):
        res.append(pain(f"om{j}", ONSET + timedelta(days=10 + j), v))
    res.append(pain("o2", order - timedelta(days=1), pains[-1]))
    res.append(proc("order", m.MRI_ORDER, order, "ep"))
    return res + list(extra)


def order_date(resources) -> date:
    o = next(r for r in resources if r["resourceType"] == "Procedure"
             and r["code"]["coding"][0]["code"] == m.MRI_ORDER["code"])  # fmt: skip
    return date.fromisoformat(o["performedPeriod"]["start"][:10])
