"""What code adds to a case's record after its notes are written, for rubric v1 (G3; D-037;
docs/specs/record-extras.md). No model is involved, and the notes and prompts don't change.

- **The weakness exam result.** About QUALIFY_RATE of neuro-deficit patients, by a seeded draw,
  get one exam Observation stating side, grade and course: "Muscle strength, left lower limb
  (exam): 4/5, worse than at the previous visit." Rubric v1 makes that C6 `MET`. The rest keep
  only the coded weakness, a doubtful red flag (`NEEDS_JUDGMENT`, D-021), so the nurse path
  stays tested.
- **The onset citation** (rubric v1, Q9). When symptoms began less than four weeks before the
  request, the conservative-care concept cites the record's onset lines, `REFUTING`.
"""

import hashlib
import re
from dataclasses import dataclass

from policylens.data.synthea import cohort
from policylens.fhir import render
from policylens.schemas import Document

QUALIFY_RATE = 0.70
SIDES = ("left lower limb", "right lower limb")
BOTH = "both lower limbs"
GRADES = (3, 4)
COURSE = "worse than at the previous visit"
# A note that speaks of both legs makes the exam bilateral, so the record never contradicts it.
BOTH_LEGS = re.compile(r"\b(both|bilateral(ly)?)\b[^.\n]*\b(legs?|lower (limbs?|extremit))|"
                       r"\blower (extremities|limbs)\b|\blegs\b", re.I)  # fmt: skip
WEAKNESS = re.compile(r"weak|strength|paresis|foot drop", re.I)
EPISODE = re.compile(r"Condition: (Low back pain|Sciatica)\b")
FOUR_WEEKS = 28  # days


@dataclass
class Extra:
    concept: str
    item: str
    role: str
    injection: str
    template_id: str | None
    document_id: str
    start_char: int
    end_char: int
    quote: str


def _h(case_id: str, salt: str) -> int:
    return int(hashlib.sha256(f"{case_id}:{salt}".encode()).hexdigest(), 16)


def exam_draw(case_id: str) -> bool:
    """The seeded per-case draw: about QUALIFY_RATE of neuro-deficit cases get the exam line."""
    return _h(case_id, "weakness_exam") / 2**256 < QUALIFY_RATE


def exam_side(case_id: str, notes_text: str) -> str:
    """The side the notes give the weakness, so the record never contradicts them: the sides
    named in sentences about weakness or strength, else both legs when a note speaks of both,
    else left or right, seeded."""
    sides = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n", notes_text):
        if WEAKNESS.search(sentence):
            sides |= {m.group(0).lower() for m in re.finditer(r"\b(left|right)\b", sentence, re.I)}
    if sides == {"left"}:
        return SIDES[0]
    if sides == {"right"}:
        return SIDES[1]
    if sides or BOTH_LEGS.search(notes_text):
        return BOTH
    return SIDES[_h(case_id, "exam_side") % 2]


def exam_resource(case_id: str, facts: cohort.PatientFacts, notes_text: str) -> dict | None:
    """The exam Observation for a neuro-deficit patient who wins the draw, else None."""
    if "neuro_deficit" not in facts.red_flags or not exam_draw(case_id):
        return None
    side = exam_side(case_id, notes_text)
    return {
        "resourceType": "Observation",
        "id": f"strength-{case_id}",
        "status": "final",
        "code": {"coding": [render.STRENGTH_EXAM]},
        "bodySite": {"text": side},
        "valueQuantity": {"value": GRADES[_h(case_id, "exam_grade") % 2], "unit": "/5"},
        "interpretation": [{"text": COURSE}],
        "effectiveDateTime": facts.requested_on.isoformat(),
    }


def is_exam_document(d: Document) -> bool:
    return d.kind == "fhir_resource" and d.source.startswith("Observation/strength-")


def _first_line(d: Document, concept: str, item: str, role: str, upto: int = 1) -> Extra:
    end = 0
    for _ in range(upto):
        nl = d.text.find("\n", end)
        end = len(d.text) if nl < 0 else nl + 1
    end = end - 1 if d.text[end - 1 : end] == "\n" else end
    span = d.span(0, end)
    return Extra(concept, item, role, "NONE", None, d.document_id, span.start_char,
                 span.end_char, span.quote)  # fmt: skip


def onset_document(facts: cohort.PatientFacts, record_docs: list[Document]) -> Document | None:
    """The rendered episode condition whose onset is the episode's, if the symptoms are under
    four weeks old at the request; else None."""
    if (facts.requested_on - facts.onset).days >= FOUR_WEEKS:
        return None
    line = f"Onset: {facts.onset.isoformat()}."
    docs = [d for d in record_docs if EPISODE.match(d.text) and line in d.text.split("\n")]
    if not docs:
        raise ValueError("no rendered episode condition carries the episode's onset")
    return docs[0]


@dataclass
class Extras:
    documents: list[Document]
    spans: list[Extra]


def extras(case_id: str, facts: cohort.PatientFacts, notes_text: str,
           record_docs: list[Document], cons_status: str) -> Extras:  # fmt: skip
    """The documents and spans code adds to one case's record after its notes."""
    docs, spans = [], []
    r = exam_resource(case_id, facts, notes_text)
    if r is not None:
        d = render.render_resource(r, case_id, facts.requested_on)
        docs.append(d)
        spans.append(_first_line(d, "RF", "RF-exam", "SUPPORTING"))
    onset = onset_document(facts, record_docs)
    if onset is not None:
        if cons_status != "NOT_MET":
            raise ValueError(f"{case_id}: symptoms under four weeks, but care is {cons_status}")
        # The condition and its onset, as one run (rubric v1, rule 2): neither line settles C2
        # alone.
        spans.append(_first_line(onset, "CONS", "CONS-onset", "REFUTING", upto=2))
    return Extras(docs, spans)
