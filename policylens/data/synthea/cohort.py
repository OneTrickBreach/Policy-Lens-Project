"""Recompute each patient's facts from their exported FHIR bundle, and check the cohort (B6.1).

Synthea doesn't export module attributes, so everything downstream (the renderer, the note
generator, case assembly) reads facts from the bundle alone. This module is the one place
that does it; `summarize` checks the realized rates against the spec's targets with
Bonferroni-corrected Wilson intervals (docs/specs/synthea-lbp-module.md).
"""

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from policylens.data.synthea import build_modules as m
from policylens.eval.wilson import wilson
from policylens.fhir.render import round_score

EPISODE_CODES = {m.LBP["code"]: False, m.SCIATICA["code"]: True}  # code -> radicular
HISTORY_FLAGS = {m.CANCER_HISTORY["code"]: "cancer", m.OSTEOPOROSIS["code"]: "osteoporosis"}
PRESENTING_FLAGS = {
    m.LEG_WEAKNESS["code"]: "neuro_deficit",
    m.SADDLE_NUMBNESS["code"]: "cauda_equina",
    m.URINE_RETENTION["code"]: "cauda_equina",
    m.FEVER["code"]: "infection",
    m.IV_DRUG_USE["code"]: "infection",
    m.IMMUNOSUPPRESSION["code"]: "infection",
    m.FALL["code"]: "fall",
    m.WEIGHT_LOSS["code"]: "weight_loss_night",
    m.NIGHT_PAIN["code"]: "weight_loss_night",
}
NSAID_CODES = {c["code"] for c in m.NSAIDS}
BACKGROUND = {
    "prn_analgesic": ("MedicationRequest", {m.ACETAMINOPHEN["code"]}),
    "other_site_injection": ("Procedure", {m.KNEE_INJECTION["code"], m.HIP_INJECTION["code"]}),
    "bph_nocturia": ("Condition", {m.NOCTURIA["code"]}),
    "resolved_uti": ("Condition", {m.UTI["code"]}),
    "benign_skin_lesion": ("Condition", {m.SKIN_LESION["code"]}),
    "weight_management": ("CarePlan", {m.WEIGHT_MANAGEMENT["code"]}),
    "resolved_influenza": ("Condition", {m.INFLUENZA["code"]}),
}


class CohortError(ValueError):
    """A bundle that breaks the module's guarantees: a module bug, never something to skip."""


@dataclass
class PTCourse:
    reason: str  # display of the condition the course treats
    visits: list[date]

    @property
    def weeks(self) -> int:
        return (self.visits[-1] - self.visits[0]).days // 7 if self.visits else 0


@dataclass
class PatientFacts:
    patient_id: str
    gender: str
    birth_date: date
    onset: date
    radicular: bool
    requested_on: date
    red_flags: list[str]  # types, e.g. "cancer", "neuro_deficit", "trauma_osteoporosis"
    prior_mri: date | None
    pt_referral: bool
    pt_course: PTCourse | None  # the episode's course, up to the order date
    nsaid: str | None  # display
    response: str | None  # no_response | partial | resolved | resolved_recurred | None
    treatment: str  # surgery | injection | none
    order_during_care: bool
    background: dict[str, bool] = field(default_factory=dict)
    other_pt_courses: list[PTCourse] = field(default_factory=list)
    earlier_back_episode: bool = False
    past_spine_consult: bool = False
    minor_fall: bool = False

    @property
    def branch(self) -> str:
        return "red_flag" if self.red_flags else "uncomplicated"

    @property
    def care_bucket(self) -> str:
        """Measured as the renderer measures it, at the order date (spec, rates table)."""
        if self.pt_course is None or not self.pt_course.visits:
            return "none"
        w = self.pt_course.weeks
        return "under_4" if w < 4 else "w4_6" if w <= 6 else "w6_12"

    @property
    def age_at_request(self) -> int:
        b, r = self.birth_date, self.requested_on
        return r.year - b.year - ((r.month, r.day) < (b.month, b.day))

    def to_json(self) -> dict:
        d = asdict(self)
        d.update(branch=self.branch, care_bucket=self.care_bucket,
                 age_at_request=self.age_at_request)  # fmt: skip
        return json.loads(json.dumps(d, default=str))


def _day(value: str) -> date:
    """The calendar date of a FHIR dateTime, as written (Synthea writes local time)."""
    return date.fromisoformat(value[:10])


def _coding(r: dict) -> dict:
    if r["resourceType"] == "MedicationRequest":
        return r["medicationCodeableConcept"]["coding"][0]
    if r["resourceType"] == "CarePlan":
        return r["category"][-1]["coding"][0]
    return r["code"]["coding"][0]


def _when(r: dict) -> date | None:
    for key in ("onsetDateTime", "authoredOn", "effectiveDateTime"):
        if key in r:
            return _day(r[key])
    for key in ("performedPeriod", "period"):
        if key in r:
            return _day(r[key]["start"])
    return None


def load(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [e["resource"] for e in json.load(f)["entry"]]


def facts(resources: list[dict]) -> PatientFacts:
    """Every fact the spec's tables name, recomputed from one patient's resources."""
    patient = next(r for r in resources if r["resourceType"] == "Patient")
    by_type: dict[str, list[dict]] = {}
    for r in resources:
        by_type.setdefault(r["resourceType"], []).append(r)
    conditions = by_type.get("Condition", [])
    procedures = by_type.get("Procedure", [])

    episodes = [c for c in conditions if _coding(c)["code"] in EPISODE_CODES
                and _when(c) >= m.ONSET_START]  # fmt: skip
    if len(episodes) != 1:
        raise CohortError(f"{patient['id']}: {len(episodes)} LBP episodes on or after onset start")
    episode = episodes[0]
    # Synthea links care to whichever back-pain condition it finds first, which can be an
    # earlier, resolved episode (Oct 30 review). So episode care is any care for back pain,
    # dated within this episode: never decided by the condition reference alone.
    back_refs = {f"urn:uuid:{c['id']}" for c in conditions if _coding(c)["code"] in EPISODE_CODES}
    orders = [p for p in procedures if _coding(p)["code"] == m.MRI_ORDER["code"]]
    if len(orders) != 1:
        raise CohortError(f"{patient['id']}: {len(orders)} MRI orders")
    requested_on = _when(orders[0])
    onset = _when(episode)
    if not m.ONSET_START <= onset <= requested_on:
        raise CohortError(f"{patient['id']}: onset {onset} / order {requested_on} out of order")

    def in_episode(r: dict) -> bool:
        return onset <= _when(r) <= requested_on

    def for_episode(r: dict) -> bool:
        refs = {x.get("reference") for x in r.get("reasonReference", []) + r.get("addresses", [])}
        return bool(refs & back_refs) and in_episode(r)

    flags = set()
    for c in conditions:
        code = _coding(c)["code"]
        if code in HISTORY_FLAGS and _when(c) <= requested_on:
            flags.add(HISTORY_FLAGS[code])
        if code in PRESENTING_FLAGS and in_episode(c):
            flags.add(PRESENTING_FLAGS[code])
    if {"osteoporosis", "fall"} <= flags:
        flags -= {"osteoporosis", "fall"}
        flags.add("trauma_osteoporosis")
    flags -= {"osteoporosis", "fall"}  # either alone is not a red flag here

    episode_visits = [p for p in procedures
                      if _coding(p)["code"] == m.PT_VISIT["code"] and for_episode(p)]  # fmt: skip
    visits = sorted(_when(p) for p in episode_visits)
    course = None
    if visits:  # named as the record names it, so the PT summary line can be found by it
        reason = (episode_visits[0].get("reasonReference") or [{}])[0].get("display")
        course = PTCourse(reason=reason or _coding(episode)["display"], visits=visits)
    other_courses: dict[str, list[date]] = {}
    for p in procedures:
        if _coding(p)["code"] == m.PT_VISIT["code"] and not for_episode(p):
            reason = (p.get("reasonReference") or [{}])[0].get("display", "unspecified")
            other_courses.setdefault(reason, []).append(_when(p))
    plans = [cp for cp in by_type.get("CarePlan", [])
             if _coding(cp)["code"] == m.PT_CAREPLAN["code"] and for_episode(cp)]  # fmt: skip
    order_during_care = any(
        "end" not in cp.get("period", {}) or _day(cp["period"]["end"]) > requested_on
        for cp in plans
    )

    pains = sorted((_when(o), round_score(o["valueQuantity"]["value"]))
                   for o in by_type.get("Observation", [])
                   if _coding(o)["code"] == m.PAIN["code"] and in_episode(o))  # fmt: skip
    response = None
    if course is not None and len(pains) >= 2:
        first, last, mid = pains[0][1], pains[-1][1], [v for _, v in pains[1:-1]]
        drop = first - last
        if any(v <= 2 for v in mid) and drop <= 2:
            response = "resolved_recurred"
        elif last <= 2:
            response = "resolved"
        elif drop <= 2:
            response = "no_response"
        else:
            response = "partial"

    ep_procs = {_coding(p)["code"] for p in procedures if in_episode(p)}
    treatment = "none"
    if m.SURGERY_REFERRAL["code"] in ep_procs:
        treatment = "surgery"
    elif m.INJECTION_REFERRAL["code"] in ep_procs:
        treatment = "injection"
    meds = [r for r in by_type.get("MedicationRequest", []) if _coding(r)["code"] in NSAID_CODES
            and for_episode(r)]  # fmt: skip
    prior = [_when(p) for p in procedures if _coding(p)["code"] == m.PRIOR_MRI["code"]]

    background = {}
    for name, (rtype, codes) in BACKGROUND.items():
        background[name] = any(_coding(r)["code"] in codes and _when(r) < m.ONSET_START
                               for r in by_type.get(rtype, []))  # fmt: skip
    earlier = any(_coding(c)["code"] in EPISODE_CODES and _when(c) < m.ONSET_START
                  for c in conditions)  # fmt: skip
    past_consult = any(_coding(p)["code"] == m.SURGERY_REFERRAL["code"]
                       and _when(p) < m.ONSET_START for p in procedures)  # fmt: skip
    minor_fall = any(_coding(c)["code"] == m.FALL["code"] and _when(c) < m.ONSET_START
                     for c in conditions)  # fmt: skip

    return PatientFacts(
        patient_id=patient["id"],
        gender=patient.get("gender", "unknown"),
        birth_date=date.fromisoformat(patient["birthDate"]),
        onset=onset,
        radicular=EPISODE_CODES[_coding(episode)["code"]],
        requested_on=requested_on,
        red_flags=sorted(flags),
        prior_mri=max(prior) if prior else None,
        pt_referral=any(
            _coding(p)["code"] == m.PT_REFERRAL["code"] and in_episode(p) for p in procedures
        ),  # fmt: skip
        pt_course=course,
        nsaid=_coding(meds[0])["display"] if meds else None,
        response=response,
        treatment=treatment,
        order_during_care=order_during_care,
        background=background,
        other_pt_courses=[
            PTCourse(reason=k, visits=sorted(v)) for k, v in sorted(other_courses.items())
        ],  # fmt: skip
        earlier_back_episode=earlier,
        past_spine_consult=past_consult,
        minor_fall=minor_fall,
    )


def bundle_paths(fhir_dir: Path) -> list[Path]:
    """Patient bundles only, in a stable order (Synthea also writes hospital and practitioner
    bundles)."""
    return sorted(p for p in fhir_dir.glob("*.json") if "Information" not in p.name)


# --- the cohort summary --------------------------------------------------------------------

# (name, target share, predicate, denominator predicate)
RATES = [
    ("red_flag_branch", 0.20, lambda f: f.branch == "red_flag", lambda f: True),
    *[(f"red_flag_{t}", p, lambda f, t=t: t in f.red_flags, lambda f: f.branch == "red_flag")
      for t, p in m.RED_FLAG_TYPES],
    *[(f"care_{b}", p, lambda f, b=b: f.care_bucket == b, lambda f: f.branch == "uncomplicated")
      for b, p in m.CARE_BUCKETS],
    *[(f"response_{r}", p, lambda f, r=r: f.response == r, lambda f: f.response is not None)
      for r, p in m.RESPONSES],
    ("radicular", 0.60, lambda f: f.radicular, lambda f: True),
    *[(f"treatment_{t}", p, lambda f, t=t: f.treatment == t, lambda f: f.branch == "uncomplicated")
      for t, p in m.TREATMENT],
    ("prior_mri", 0.10, lambda f: f.prior_mri is not None, lambda f: True),
    ("red_flag_nsaid", m.RED_FLAG_NSAID, lambda f: f.nsaid is not None,
     lambda f: f.branch == "red_flag"),
]  # fmt: skip


def summarize(all_facts: Iterable[PatientFacts], family_confidence: float = 0.95) -> dict:
    """Each rate with its Wilson interval at a Bonferroni-corrected confidence; `passed` when
    every target lies inside its interval."""
    all_facts = list(all_facts)
    k = len(RATES)
    confidence = 1 - (1 - family_confidence) / k
    rows = []
    for name, target, hit, denom in RATES:
        pool = [f for f in all_facts if denom(f)]
        p = wilson(sum(hit(f) for f in pool), len(pool), confidence=confidence)
        ok = p.n > 0 and p.low <= target <= p.high
        rows.append({"rate": name, "target": target, "successes": p.successes, "n": p.n,
                     "point": p.point, "low": round(p.low, 4), "high": round(p.high, 4),
                     "ok": ok})  # fmt: skip
    return {
        "patients": len(all_facts),
        "confidence_per_rate": round(confidence, 5),
        "rates": rows,
        "passed": all(r["ok"] for r in rows),
    }
