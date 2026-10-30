"""PT-missing copies (B10.1, first part; docs/specs/pt-missing-copies.md).

A copy of a dev-test case with all conservative care removed, from the rendered record and
from every note, so its outcome becomes INSUFFICIENT_DOCUMENTATION (acceptance criterion 5).
No LLM: notes lose whole sentences, deterministically, and every surviving planted span is
located again in the new text.
"""

import re
from dataclasses import dataclass
from datetime import date

from policylens.data.splits import case_id as make_case_id
from policylens.data.synthea import build_modules as m
from policylens.fhir import render
from policylens.schemas import Document, PARequest, canonical_text

TRANSFORM = "pt-missing-v1"
LEXICON_VERSION = "1"
# Case-insensitive terms for conservative care; `\bPT\b` is matched case-sensitively, apart.
CARE_TERMS = re.compile(
    r"therap|physiotherap|rehab|exercise|stretch|\bsessions?\b|ibuprofen|naproxen|meloxicam|celecoxib|"
    r"acetaminophen|advil|motrin|aleve|mobic|celebrex|tylenol|nsaid|anti-inflammator|"
    r"conservative|analgesic|\bHEP\b|physio\b|home program|activity modification|"
    r"(pain|anti-?inflammatory) medication|heating pad|menthol|liniment|stay active|bed rest",
    re.I,
)
PT_ABBREV = re.compile(r"\bPT\b(?!/INR)")
# Text the terms would match that isn't conservative care: never counted, never removed.
EXCLUSIONS = re.compile(
    r"(statin|anticoagulation|radiation|chemo|hormone|insulin|antibiotic) therapy|"
    r"therapeutic|exercise tolerance|exercise stress test",
    re.I,
)
# Resources that are conservative care, or PT of any kind (its summary line would say "PT").
CARE_CODES = {
    m.PT_REFERRAL["code"],
    m.PT_CAREPLAN["code"],
    m.PT_VISIT["code"],
    m.HOME_EXERCISE["code"],
    m.ACETAMINOPHEN["code"],
} | {c["code"] for c in m.NSAIDS}
CARE_TYPES = ("Procedure", "CarePlan", "MedicationRequest")
# A sentence ends at . ! or ?, but not at a decimal point ("7.5 mg") (Phase 1 review).
SENTENCE = re.compile(r"(?:[^\n.!?]|(?<=\d)\.(?=\d))*(?:[.!?]+|$)", re.M)


class NotEligible(ValueError):
    """The source case can't give a clean copy; it is skipped, never edited by hand."""


def mentions_care(text: str) -> bool:
    cleaned = EXCLUSIONS.sub(" ", text)
    return bool(CARE_TERMS.search(cleaned) or PT_ABBREV.search(cleaned))


def drop_care_sentences(text: str) -> str:
    """The text without every sentence that mentions conservative care. Deterministic."""
    out, last = [], 0
    for mm in SENTENCE.finditer(text):
        s, e = mm.span()
        while s < e and text[s] == " ":  # the space before belongs to the previous sentence
            s += 1
        if s == e:
            continue
        if mentions_care(text[s:e]):
            out.append(text[last:s])
            # also drop the whitespace that followed the sentence on the same line
            while e < len(text) and text[e] == " ":
                e += 1
            last = e
    out.append(text[last:])
    return "".join(out)


def strip_record(resources: list[dict]) -> list[dict]:
    def care(r):
        if r["resourceType"] not in CARE_TYPES:
            return False
        return render._coding(r).get("code") in CARE_CODES

    return [r for r in resources if not care(r)]


@dataclass
class Copy:
    case: PARequest
    record: dict  # the copy's generation record (concept level)
    source: dict  # the side-file row: derived_from, transform, lexicon version


def eligible(record: dict) -> bool:
    """From the source's generation record: would removing conservative care, and only that,
    turn an approvable case into a documentation request? (spec, "Which cases are copied")"""
    s = record["status"]
    return (record["partition"] == "dev-test" and record["pool"] in ("gold", "silver")
            and s.get("RF") == "NOT_MET" and s.get("CONS") == "MET"
            and all(s.get(c) == "MET" for c in ("TX", "ORD", "EXAM"))
            and "CONTRADICTION" not in record["hard"]
            and not any(p["role"] == "REFUTING" and p["concept"] != "RF"
                        for p in record["planted"]))  # fmt: skip


def make_copy(source: PARequest, record: dict, resources: list[dict],
              requested_on: date) -> Copy:  # fmt: skip
    if not eligible(record):
        raise NotEligible(f"{source.case_id}: not an eligible source")
    if source.split != "dev":
        raise NotEligible(f"{source.case_id}: only dev cases are copied")
    cid = make_case_id(source.patient_id, salt=f":{TRANSFORM}")
    docs = render.render_case(strip_record(resources), cid, requested_on)
    old_docs = {d.document_id: d for d in source.documents}
    new_by_old: dict[str, Document] = {}
    for d in source.documents:
        if d.kind != "note":
            continue
        text = canonical_text(drop_care_sentences(d.text))
        if not text.strip():
            raise NotEligible(f"{source.case_id}: a note would be empty")
        owner = d.document_id.split(":")[1].replace(source.case_id, cid, 1)
        nd = Document.build(kind="note", owner_id=owner, text=text, source=d.source, case_id=cid)
        new_by_old[d.document_id] = nd
        docs.append(nd)
    planted = []
    for p in record["planted"]:
        if p["concept"] == "CONS":
            continue
        old = old_docs[p["document_id"]]
        if old.kind != "note":  # rendered spans: find the same line in the new rendering
            target = next((d for d in docs if d.kind == "fhir_resource" and p["quote"] in d.text),
                          None)  # fmt: skip
        else:
            target = new_by_old[old.document_id]
        if target is None or p["quote"] not in target.text:
            raise NotEligible(f"{source.case_id}: {p['concept']} evidence lost with the PT text")
        start = target.text.rindex(p["quote"])  # the last occurrence, as generation places it
        span = target.span(start, start + len(p["quote"]))
        planted.append({**p, "document_id": target.document_id, "start_char": span.start_char,
                        "end_char": span.end_char})  # fmt: skip
    for d in docs:
        scanned = d.kind == "note" or d.source.split("/")[0] in CARE_TYPES
        if scanned and mentions_care(d.text):
            raise NotEligible(f"{source.case_id}: conservative care survives in {d.source}")
    case = PARequest(case_id=cid, patient_id=source.patient_id, pool="adversarial", split="dev",
                     procedure=source.procedure, requested_on=source.requested_on,
                     documents=docs, generator=dict(source.generator))  # fmt: skip
    status = {**record["status"], "CONS": "NOT_DOCUMENTED"}
    copy_record = {**record, "case_id": cid, "pool": "adversarial", "status": status,
                   "planted": planted, "notes": [d.document_id for d in new_by_old.values()],
                   "hard": [h for h in record["hard"] if h not in ("BURIED", "VAGUE")],
                   "near_miss": [t for t in record.get("near_miss", [])
                                 if not t.startswith(("NM-CONS", "VD-"))]}  # fmt: skip
    side = {"case_id": cid, "derived_from": source.case_id, "transform": TRANSFORM,
            "lexicon_version": LEXICON_VERSION, "partition": record["partition"]}  # fmt: skip
    return Copy(case, copy_record, side)
