"""The imaging order, written by code: ordering physician, clinical question, prior lumbar
imaging and signature, with the planted spans of ORD, IMG and PURPOSE (B7.1;
docs/specs/imaging-order.md). No model is involved.

    uv run python -m policylens.data.notes.order --partition validation   # rebuild dev cases

IMG and PURPOSE are planned here, not by the partition planner, so cases already generated
keep their plans and their cached notes.
"""

import argparse
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date

from policylens.data.synthea import cohort
from policylens.schemas import Document, canonical_text

ORDER_CONCEPTS = ("IMG", "PURPOSE")
OMIT_RATE = 0.10
# The red-flag screen line (option A, agreed with Track A on Oct 30): a whole-list denial on the
# order of most no-red-flag cases whose notes already screen for red flags, so C4-C6 can be
# refuted under the whole-group rule. The other 30% keep only the notes' partial denials.
SCREEN_RATE = 0.70
SCREEN_LINES = ("Red-flag screen: none identified on history and exam.",
                "Red flags: none on history or examination.",
                "Red-flag symptoms and signs: none.")  # fmt: skip
# A note that already says these settles the line, so it is never omitted (spec, "Omissions").
IMG_CUE = re.compile(r"(prior|previous|earlier|old|last)\s+(lumbar\s+)?(mri|imaging|scan)|"
                     r"no (prior |previous )?(lumbar )?(imaging|mri)|\bmri\b[^.\n]*\(20\d\d\)|"
                     r"mri of (the )?lumbar spine[^.\n]*20[12]\d", re.I)  # fmt: skip
PURPOSE_CUE = re.compile(r"\bmri\b[^.\n]*(to (evaluate|assess|rule out|exclude|investigate|look "
                         r"for|further)|for (further )?(evaluation|assessment))|(evaluate|assess|"
                         r"rule out)[^.\n]*\bmri\b|pending[^.\n]*\bmri\b|\bmri\b[^.\n]*(results|"
                         r"findings)", re.I)  # fmt: skip
PRIOR_MRI_LINE = "Procedure: MRI of lumbar spine"
SIGNATURES = {  # unchanged from notes-v6, so the signature line of every case stays as it was
    "NM-ORD-01": ("Order entered {d}; signature pending.",
                  "Pending physician signature (order created {d}).",
                  "Order placed {d}, not yet signed.", "Awaiting signature; entered {d}."),
    "NM-ORD-02": ("Signed by the ordering physician; date not recorded.",
                  "Electronically signed; no date on the order.", "Signature on file, undated.",
                  "Signed (date missing)."),
    "signed": ("Signed and dated {d} by the ordering physician.",
               "Electronically signed by the ordering physician on {d}.",
               "Ordering physician signature: {d}."),
}  # fmt: skip
ORDERED_BY = ("Ordered by: treating primary care physician.",
              "Ordered by: the patient's attending primary care physician.",
              "Ordering provider: treating primary care physician.")  # fmt: skip
RED_FLAG_QUESTION = {
    "cancer": ("rule out metastatic disease given a history of cancer.",
               "evaluate for spinal metastasis in a patient with prior malignancy."),
    "infection": ("rule out spinal infection.", "evaluate for discitis or epidural abscess."),
    "weight_loss_night": ("rule out malignancy given unexplained weight loss and night pain.",
                          "evaluate for a neoplastic cause of night pain and weight loss."),
    "neuro_deficit": ("evaluate the cause of lower limb weakness.",
                      "assess for nerve root compression causing lower limb weakness."),
    "cauda_equina": ("rule out cauda equina compression.",
                     "evaluate for cauda equina syndrome."),
    "trauma_osteoporosis": ("rule out a vertebral compression fracture after a fall.",
                            "evaluate for an osteoporotic fracture after a fall."),
}  # fmt: skip
TREATMENT_QUESTION = {
    "surgery": ("surgical planning: findings will guide the spine surgery referral.",
                "findings will decide whether to proceed with surgical consultation."),
    "injection": ("injection planning: findings will guide an epidural steroid injection.",
                  "findings will decide whether to proceed with a spinal injection."),
}  # fmt: skip
DISC_QUESTION = {
    True: ("assess for disc herniation with nerve root compression.",
           "evaluate for a herniated disc compressing a nerve root."),
    False: ("assess for degenerative disc disease as the cause of persistent low back pain.",
            "evaluate for degenerative disc disease."),
}  # fmt: skip


@dataclass
class OrderSpan:
    concept: str
    item: str
    role: str
    injection: str
    template_id: str | None
    document_id: str
    start_char: int
    end_char: int
    quote: str


@dataclass
class Order:
    doc: Document
    spans: list[OrderSpan]
    status: dict[str, str]  # IMG, PURPOSE
    omitted: list[str] = field(default_factory=list)
    screened: bool = False  # the order carries the red-flag screen line


def _pick(case_id: str, salt: str, options) -> str:
    return options[int(hashlib.sha256(f"{case_id}:{salt}".encode()).hexdigest(), 16)
                   % len(options)]  # fmt: skip


def omit_draw(case_id: str, concept: str) -> bool:
    """The seeded, per-case omission draw: about OMIT_RATE of cases, independent per line."""
    h = int(hashlib.sha256(f"{case_id}:omit:{concept}".encode()).hexdigest(), 16)
    return h / 2**256 < OMIT_RATE


def screen_draw(case_id: str) -> bool:
    """The seeded, per-case draw for the red-flag screen line: about SCREEN_RATE of the
    eligible cases, independent of the omission draws."""
    h = int(hashlib.sha256(f"{case_id}:rf_screen".encode()).hexdigest(), 16)
    return h / 2**256 < SCREEN_RATE


def question(case_id: str, facts: cohort.PatientFacts, tx_status: str) -> str:
    if facts.red_flags:
        options = RED_FLAG_QUESTION[sorted(facts.red_flags)[0]]
    elif tx_status == "MET" and facts.treatment in TREATMENT_QUESTION:
        options = TREATMENT_QUESTION[facts.treatment]
    else:
        options = DISC_QUESTION[facts.radicular]
    text = _pick(case_id, "question", options)
    return f"Clinical question: {text[0].upper()}{text[1:]}"


def imaging_line(facts: cohort.PatientFacts) -> str:
    if facts.prior_mri is None:
        return "Prior lumbar imaging: none."
    return f"Prior lumbar imaging: MRI lumbar spine, {facts.prior_mri:%B %Y}."


def build(case_id: str, facts: cohort.PatientFacts, *, tx_status: str, variant: str,
          notes_text: str, record_docs: list[Document], rf_status: str) -> Order:  # fmt: skip
    """The order document, its spans and the IMG/PURPOSE statuses. `notes_text` is every note
    of the case, `record_docs` its rendered record, `rf_status` the plan's RF status.

    The red-flag screen line goes only on a case with no red flag whose notes screen for red
    flags (RF planned NOT_MET), so it never contradicts a note, and a case planned silent on
    red flags stays silent."""
    d: date = facts.requested_on
    sig = _pick(case_id, "order", SIGNATURES[variant]).format(d=d)  # same hash as notes-v6
    by = _pick(case_id, "ordered_by", ORDERED_BY)
    q = question(case_id, facts, tx_status)
    img = imaging_line(facts)
    omitted = []
    if omit_draw(case_id, "PURPOSE") and not PURPOSE_CUE.search(notes_text):
        omitted.append("PURPOSE")
    if omit_draw(case_id, "IMG") and not IMG_CUE.search(notes_text):
        omitted.append("IMG")
    screened = not facts.red_flags and rf_status == "NOT_MET" and screen_draw(case_id)
    screen = _pick(case_id, "rf_screen_line", SCREEN_LINES)
    indication = "sciatica" if facts.radicular else "low back pain"
    lines = ["Imaging order", "Study: MRI lumbar spine without contrast.",
             f"Indication: {indication}.", by]  # fmt: skip
    if "PURPOSE" not in omitted:
        lines.append(q)
    if screened:
        lines.append(screen)
    if "IMG" not in omitted:
        lines.append(img)
    lines.append(sig)
    doc = Document.build(kind="note", owner_id=f"{case_id}-order",
                         text=canonical_text("\n".join(lines) + "\n"), source="imaging_order",
                         case_id=case_id)  # fmt: skip

    def at(d_: Document, text: str, *rest) -> OrderSpan:
        start = d_.text.index(text)
        span = d_.span(start, start + len(text))
        return OrderSpan(*rest[:5], d_.document_id, span.start_char, span.end_char, span.quote)

    spans = []
    if variant == "signed":
        spans += [at(doc, by, "ORD", "ORD-by", "SUPPORTING", "NONE", None),
                  at(doc, sig, "ORD", "ORD-sig", "SUPPORTING", "NONE", None)]  # fmt: skip
    else:  # NOT_MET keeps no SUPPORTING span (taxonomy, status rules)
        spans.append(at(doc, sig, "ORD", "ORD-sig", "REFUTING", "NEAR_MISS", variant))
    status = {"PURPOSE": "NOT_DOCUMENTED" if "PURPOSE" in omitted else "MET"}
    if "PURPOSE" not in omitted:
        spans.append(at(doc, q, "PURPOSE", "PURPOSE", "SUPPORTING", "NONE", None))
    if screened:
        spans.append(at(doc, screen, "RF", "RF-screen", "REFUTING", "NONE", None))
    prior_docs = [x for x in record_docs if x.text.startswith(PRIOR_MRI_LINE)]
    if facts.prior_mri is None:
        if prior_docs:
            raise ValueError(f"{case_id}: the record shows a lumbar MRI the facts don't")
        status["IMG"] = "NOT_DOCUMENTED" if "IMG" in omitted else "MET"
        if "IMG" not in omitted:
            spans.append(at(doc, img, "IMG", "IMG", "SUPPORTING", "NONE", None))
    else:
        if not prior_docs:
            raise ValueError(f"{case_id}: the prior MRI isn't in the rendered record")
        status["IMG"] = "NOT_MET"  # the record refutes it even when the order line is omitted
        first = prior_docs[0].text.split("\n", 1)[0]
        spans.append(at(prior_docs[0], first, "IMG", "IMG-rec", "REFUTING", "NONE", None))
        if "IMG" not in omitted:
            spans.append(at(doc, img, "IMG", "IMG", "REFUTING", "NONE", None))
    return Order(doc, spans, status, omitted, screened)


# --- rebuilding committed dev cases (no model calls) ----------------------------------------


def rebuild_case(case: dict, record: dict, facts: cohort.PatientFacts) -> tuple[dict, dict]:
    """The case with its new order document, and the record with the order's spans replaced.
    Every other document and span is left exactly as it was."""
    docs = [Document.model_validate(d) for d in case["documents"]]
    old = [d for d in docs if d.source == "imaging_order"]
    if len(old) != 1:
        raise ValueError(f"{case['case_id']}: expected one imaging order, found {len(old)}")
    notes = "\n".join(d.text for d in docs if d.kind == "note" and d.source != "imaging_order")
    record_docs = [d for d in docs if d.kind == "fhir_resource"]
    variant = next((t for t in record["near_miss"] if t.startswith("NM-ORD-")), "signed")
    o = build(case["case_id"], facts, tx_status=record["status"]["TX"], variant=variant,
              notes_text=notes, record_docs=record_docs,
              rf_status=record["status"]["RF"])  # fmt: skip
    new_case = dict(case, documents=[json.loads((o.doc if d is old[0] else d).model_dump_json())
                                     for d in docs])  # fmt: skip
    keep = [p for p in record["planted"] if p["document_id"] != old[0].document_id
            and p["concept"] not in ("ORD", *ORDER_CONCEPTS)]  # fmt: skip
    new_record = dict(
        record,
        planted=keep + [vars(s) for s in o.spans],
        status={**record["status"], **o.status},
        order_omitted=o.omitted,
        order_screened=o.screened,
    )
    return new_case, new_record


def main() -> None:
    from policylens.data import cases as case_io
    from policylens.data import splits
    from policylens.data.notes import generate as g
    from policylens.schemas import PARequest

    ap = argparse.ArgumentParser(description="Rebuild the imaging orders of a dev partition")
    ap.add_argument("--partition", required=True,
                    choices=[p for p in splits.PARTITIONS if p != "holdout"])  # fmt: skip
    a = ap.parse_args()
    cases_path, rec_path = case_io.dev_path(a.partition), g.record_path(a.partition)
    records = {r["case_id"]: r for r in g.read_records(rec_path)}
    cases = [json.loads(x) for x in cases_path.read_text(encoding="utf-8").splitlines() if x]
    patients = {c["case_id"]: c["patient_id"] for c in cases}
    wanted = set(patients.values())
    rows = {}
    for line in (g.COHORT_DIR / "facts.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["patient_id"] in wanted:  # this partition's patients only
            rows[row["patient_id"]] = row
    out_cases, out_records = [], []
    for c in cases:
        facts = cohort.facts(cohort.load(g.COHORT_DIR / rows[c["patient_id"]]["bundle"]))
        nc, nr = rebuild_case(c, records[c["case_id"]], facts)
        out_cases.append(PARequest.model_validate(nc))
        out_records.append(nr)
    case_io.write_dev_cases(a.partition, out_cases)
    g.write_records(rec_path, out_records)
    omitted = sum(bool(r["order_omitted"]) for r in out_records)
    print(f"{a.partition}: {len(out_cases)} orders rebuilt, {omitted} with an omitted line")


if __name__ == "__main__":
    main()
