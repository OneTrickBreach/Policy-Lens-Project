"""Deterministic canonical text for a patient's FHIR resources (B6.2, D-015).

Each rendered resource becomes one `fhir_resource` Document that stage 1 and stage 2 cite like
a note. The formats are a contract: see docs/specs/fhir-render.md. Change any of them only
with RENDERER_VERSION, which goes into every document ID.
"""

from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from policylens.data.synthea import build_modules as m
from policylens.schemas import Document, canonical_text

RENDERER_VERSION = "2"  # v2 (Oct 30): history findings render as history, not "active"

# Findings that record a past history ("H/O: ..."). They have no end date, so v1 rendered them
# "Status: active", and the note generator read an old cancer as active cancer.
HISTORY_CODES = {m.CANCER_HISTORY["code"]}

RENDERED_TYPES = ("Condition", "Procedure", "MedicationRequest", "CarePlan", "Observation")
SYSTEM_NAMES = {
    "http://snomed.info/sct": "SNOMED",
    "http://loinc.org": "LOINC",
    "http://www.nlm.nih.gov/research/umls/rxnorm": "RxNorm",
}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _module_codes() -> set[str]:
    """Every code the two LBP modules emit: the allowlist of what is rendered."""
    codes = set()
    for value in vars(m).values():
        items = value if isinstance(value, tuple) else (value,)
        for item in items:
            if isinstance(item, dict) and {"system", "code", "display"} <= item.keys():
                codes.add(item["code"])
    return codes


# The weakness exam result (D-037): not emitted by Synthea, but added by code after the notes
# (policylens/data/notes/exam.py). A local code, so no real terminology code is invented. It is
# a new format; every existing one renders as before, so RENDERER_VERSION stays.
STRENGTH_EXAM = {"system": "urn:policylens:exam", "code": "lower-limb-strength",
                 "display": "Muscle strength of lower limb"}  # fmt: skip
MODULE_CODES = _module_codes() | {STRENGTH_EXAM["code"]}


def round_score(value: float) -> int:
    """Pain scores are rendered, and banded, as integers rounded half up."""
    return int(Decimal(str(value)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _day(value: str) -> date:
    return date.fromisoformat(value[:10])


def _coding(r: dict) -> dict:
    if r["resourceType"] == "MedicationRequest":
        return r["medicationCodeableConcept"]["coding"][0]
    if r["resourceType"] == "CarePlan":
        return r["category"][-1]["coding"][0]
    return r["code"]["coding"][0]


def _when(r: dict) -> date:
    for key in ("onsetDateTime", "authoredOn", "effectiveDateTime"):
        if key in r:
            return _day(r[key])
    for key in ("performedPeriod", "period"):
        if key in r:
            return _day(r[key]["start"])
    raise ValueError(f"{r['resourceType']}/{r['id']} has no date")


def _named(c: dict) -> str:
    system = SYSTEM_NAMES.get(c.get("system", ""), c.get("system", ""))
    return f"{c['display']} ({system} {c['code']})"


def _short(d: date, with_year: bool) -> str:
    s = f"{MONTHS[d.month - 1]} {d.day}"
    return f"{s}, {d.year}" if with_year else s


def pt_summary(reason: str, visits: list[date]) -> str:
    """The one-line PT course summary (spec, "The PT summary line")."""
    visits = sorted(visits)
    first, last = visits[0], visits[-1]
    n, weeks = len(visits), (last - first).days // 7
    sessions = f"{n} session{'s' if n != 1 else ''}"
    if n == 1:
        span = _short(first, True)
    elif first.year == last.year:
        span = f"{_short(first, False)} to {_short(last, True)}"
    else:
        span = f"{_short(first, True)} to {_short(last, True)}"
    return f"PT for {reason.lower()}: {sessions}, {span}, {weeks} week{'s' if weeks != 1 else ''}"


DAILY = {1: "once daily", 2: "twice daily", 3: "three times daily", 4: "four times daily"}


def _dosage(r: dict) -> str:
    """The order's dosage as written in its dosageInstruction; an unknown shape is an error,
    never a guess (Phase 1 review)."""
    instructions = r.get("dosageInstruction") or []
    if any(d.get("asNeededBoolean") for d in instructions):
        return "as needed"
    for d in instructions:
        rep = d.get("timing", {}).get("repeat", {})
        daily = rep.get("periodUnit") == "d" and float(rep.get("period", 0)) == 1.0
        if daily and (freq := rep.get("frequency")) in DAILY:
            return DAILY[freq]
    raise ValueError(f"MedicationRequest/{r.get('id')}: dosage not recognized")


def _age(birth: date, on: date) -> int:
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def _reason(r: dict, conditions: dict[str, dict]) -> str | None:
    for ref in r.get("reasonReference", []) + r.get("addresses", []):
        target = conditions.get(ref.get("reference", ""))
        if target is not None:
            return _coding(target)["display"]
        if ref.get("display"):
            return ref["display"]
    return None


def _render_one(r: dict, as_of: date, conditions: dict[str, dict],
                pt_visits: list[dict]) -> str:  # fmt: skip
    c = _coding(r)
    t = r["resourceType"]
    reason = _reason(r, conditions)
    lines: list[str] = []
    if t == "Condition":
        ended = _day(r["abatementDateTime"]) if "abatementDateTime" in r else None
        if c["code"] in HISTORY_CODES:
            lines += [f"Condition: {_named(c)}.", f"Recorded: {_when(r).isoformat()}.",
                      "Status: past history."]  # fmt: skip
        elif ended is not None and ended <= as_of:
            lines += [f"Condition: {_named(c)}.", f"Onset: {_when(r).isoformat()}.",
                      f"Status: resolved on {ended.isoformat()}."]  # fmt: skip
        else:
            lines += [f"Condition: {_named(c)}.", f"Onset: {_when(r).isoformat()}.",
                      "Status: active."]  # fmt: skip
    elif t == "Procedure":
        lines += [f"Procedure: {_named(c)}.", f"Date: {_when(r).isoformat()}."]
    elif t == "MedicationRequest":
        lines += [f"Medication: {_named(c)}.", f"Prescribed: {_when(r).isoformat()}.",
                  f"Dosage: {_dosage(r)}."]  # fmt: skip
    elif t == "Observation" and c["code"] == STRENGTH_EXAM["code"]:
        grade = r["valueQuantity"]["value"]
        course = r["interpretation"][0]["text"]
        lines += [f"Muscle strength, {r['bodySite']['text']} (exam): {grade}/5, {course}.",
                  f"Date: {_when(r).isoformat()}."]  # fmt: skip
    elif t == "Observation":
        score = round_score(r["valueQuantity"]["value"])
        lines += [f"Pain severity, 0-10 (reported): {score}.", f"Date: {_when(r).isoformat()}."]
    elif t == "CarePlan":
        start = _when(r)
        end = _day(r["period"]["end"]) if "end" in r.get("period", {}) else None
        if c["code"] == m.PT_CAREPLAN["code"]:
            refs = {a.get("reference") for a in r.get("addresses", [])}
            days = [_when(p) for p in pt_visits
                    if {x.get("reference") for x in p.get("reasonReference", [])} & refs
                    and start <= _when(p) <= min(end or as_of, as_of)]  # fmt: skip
            if days:
                lines.append(pt_summary(reason or "unspecified reason", days))
        lines += [f"Care plan: {_named(c)}.", f"Started: {start.isoformat()}."]
        lines.append(f"Ended: {end.isoformat()}." if end is not None and end <= as_of
                     else f"Ongoing as of {as_of.isoformat()}.")  # fmt: skip
        acts = [a["detail"]["code"]["coding"][0]["display"] for a in r.get("activity", [])
                if "detail" in a]  # fmt: skip
        if acts:
            lines.append(f"Activities: {'; '.join(acts)}.")
    if reason and t != "Condition":
        lines.append(f"Reason: {reason}.")
    return "\n".join(lines)


def renderable(resources: Iterable[dict], as_of: date) -> list[dict]:
    """The episode's and background's resources dated on or before `as_of`, in document
    order (spec, "What is rendered")."""
    keep = [r for r in resources
            if r["resourceType"] in RENDERED_TYPES and _coding(r).get("code") in MODULE_CODES
            and _when(r) <= as_of]  # fmt: skip
    return sorted(keep, key=lambda r: (_when(r), r["resourceType"], r["id"]))


def _document(case_id: str, t: str, rid: str, text: str) -> Document:
    return Document.build(kind="fhir_resource", owner_id=f"{case_id}-{t}-{rid}-r{RENDERER_VERSION}",
                          text=canonical_text(text), source=f"{t}/{rid}", case_id=case_id,
                          renderer_version=RENDERER_VERSION)  # fmt: skip


def render_resource(r: dict, case_id: str, as_of: date) -> Document:
    """One resource added after the rest of the record was rendered, such as the weakness exam
    result: the same document format and ID scheme as render_case."""
    if r["resourceType"] not in RENDERED_TYPES or _coding(r).get("code") not in MODULE_CODES:
        raise ValueError(f"{r['resourceType']}/{r.get('id')} isn't a rendered resource")
    return _document(case_id, r["resourceType"], r["id"], _render_one(r, as_of, {}, []))


def render_case(resources: list[dict], case_id: str, as_of: date) -> list[Document]:
    """One Document for the patient (age and sex only) and one per renderable resource."""
    patient = next(r for r in resources if r["resourceType"] == "Patient")
    conditions = {f"urn:uuid:{r['id']}": r for r in resources if r["resourceType"] == "Condition"}
    kept = renderable(resources, as_of)
    pt_visits = [r for r in kept if r["resourceType"] == "Procedure"
                 and _coding(r)["code"] == m.PT_VISIT["code"]]  # fmt: skip
    age = _age(date.fromisoformat(patient["birthDate"]), as_of)
    texts = [("Patient", patient["id"],
              f"Patient: {age}-year-old {patient.get('gender', 'unknown')}.")]  # fmt: skip
    texts += [(r["resourceType"], r["id"], _render_one(r, as_of, conditions, pt_visits))
              for r in kept]  # fmt: skip
    return [_document(case_id, t, rid, text) for t, rid, text in texts]
