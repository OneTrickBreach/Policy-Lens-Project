"""The imaging order, written by code: ordering physician, clinical question, prior lumbar
imaging and signature, with the planted spans of ORD, IMG and PURPOSE (B7.1;
docs/specs/imaging-order.md). No model is involved.

    uv run python -m policylens.data.notes.order --partition validation   # rebuild dev cases
    POLICYLENS_LLM_OFFLINE=1 uv run python -m policylens.data.notes.order --partition holdout

The holdout rebuild is run by a person in their own terminal, never inside Claude Code (D-031).

IMG and PURPOSE are planned here, not by the partition planner, so cases already generated
keep their plans and their cached notes.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from policylens.data.synthea import cohort
from policylens.schemas import Document, canonical_text
from policylens.verify.span import check_span

ORDER_CONCEPTS = ("IMG", "PURPOSE")
OMIT_RATE = 0.10
# A note that already says these settles the line, so it is never omitted (spec, "Omissions").
IMG_CUE = re.compile(r"(prior|previous|earlier|old|last)\s+(lumbar\s+)?(mri|imaging|scan)|"
                     r"no (prior |previous )?(lumbar )?(imaging|mri)|\bmri\b[^.\n]*\(20\d\d\)|"
                     r"mri of (the )?lumbar spine[^.\n]*20[12]\d", re.I)  # fmt: skip
PURPOSE_CUE = re.compile(r"\bmri\b[^.\n]*(to (evaluate|assess|rule out|exclude|investigate|look "
                         r"for|further)|for (further )?(evaluation|assessment))|(evaluate|assess|"
                         r"rule out)[^.\n]*\bmri\b|pending[^.\n]*\bmri\b|\bmri\b[^.\n]*(results|"
                         r"findings)", re.I)  # fmt: skip
PRIOR_MRI_LINE = "Procedure: MRI of lumbar spine"

# --- the wording banks (G1, Phase 2 checkpoint) -----------------------------------------------
# Each value's wordings are written as one list, then dealt by DEAL_SEED into bank A (train,
# validation: where systems are tuned) and bank B (dev-test, holdout: where they are scored),
# so a rule tuned on validation meets wording it hasn't seen. Every list has an even length,
# so both banks get half. Layout draws don't depend on the bank, so both get the same mix.
DEAL_SEED = "order-banks-v1"
BANK_OF = {"train": "A", "validation": "A", "dev-test": "B", "holdout": "B"}
WORDINGS: dict[str, tuple[str, ...]] = {
    "header": ("Imaging order", "MRI order", "Radiology order", "Outpatient imaging request",
               "Imaging requisition", "Diagnostic imaging order"),
    "study": ("Study: MRI lumbar spine without contrast.", "Exam: MRI L-spine without contrast.",
              "Study requested: lumbar spine MRI without IV contrast.",
              "Exam: MRI lumbar spine w/o contrast.",
              "Imaging requested: MRI of the lumbar spine, non-contrast.",
              "Modality: MRI. Body part: lumbar spine. Contrast: none."),
    "indication": ("Indication: {x}.", "Diagnosis: {x}.", "Working diagnosis: {x}.",
                   "Presenting problem: {x}.", "Diagnosis for this order: {x}.",
                   "Primary diagnosis: {x}."),
    "ordered_by": ("Ordered by: treating primary care physician.",
                   "Ordering provider: treating primary care physician.",
                   "Ordered by: the patient's attending primary care physician.",
                   "Ordering physician: primary care (treating physician).",
                   "Requesting clinician: the patient's primary care physician.",
                   "Referring provider: treating primary care physician.",
                   "Ordered by the treating primary care physician.",
                   "Requested by the patient's primary care physician."),
    # The clinical question is a label (capitalized value after it) or a lead-in (lower-case
    # value). They are dealt separately, so each bank has the same share of lead-ins.
    "question_label": ("Clinical question:", "Reason for exam:", "Question for radiology:",
                       "Reason for study:", "Clinical indication for imaging:",
                       "Question to be answered:"),
    "question_lead": ("Requested to", "MRI requested to"),
    "question:cancer": ("rule out metastatic disease given a history of cancer.",
                        "evaluate for spinal metastasis in a patient with prior malignancy.",
                        "exclude metastatic disease of the spine; history of cancer.",
                        "assess for vertebral metastases given the cancer history.",
                        "rule out spinal metastasis in a patient with a history of malignancy.",
                        "evaluate for metastatic spread to the lumbar spine."),
    "question:infection": ("rule out spinal infection.",
                           "evaluate for discitis or epidural abscess.",
                           "exclude vertebral osteomyelitis or discitis.",
                           "assess for spinal infection.", "rule out epidural abscess.",
                           "evaluate for infection of the lumbar spine."),
    "question:weight_loss_night": (
        "rule out malignancy given unexplained weight loss and night pain.",
        "evaluate for a neoplastic cause of night pain and weight loss.",
        "exclude a spinal tumor given night pain and weight loss.",
        "assess for malignancy; unexplained weight loss and pain at night.",
        "rule out an underlying neoplasm given weight loss and night pain.",
        "evaluate for a spinal tumor as the cause of night pain."),
    "question:neuro_deficit": ("evaluate the cause of lower limb weakness.",
                               "assess for nerve root compression causing lower limb weakness.",
                               "evaluate for compression causing progressive leg weakness.",
                               "assess the cause of new motor weakness in the leg.",
                               "rule out nerve root compression with motor deficit.",
                               "evaluate lower extremity weakness for a compressive lesion."),
    "question:cauda_equina": ("rule out cauda equina compression.",
                              "evaluate for cauda equina syndrome.",
                              "exclude cauda equina syndrome.",
                              "assess for compression of the cauda equina.",
                              "rule out cauda equina syndrome urgently.",
                              "evaluate for a central disc herniation compressing the cauda "
                              "equina."),
    "question:trauma_osteoporosis": (
        "rule out a vertebral compression fracture after a fall.",
        "evaluate for an osteoporotic fracture after a fall.",
        "exclude a lumbar compression fracture following a fall.",
        "assess for a fragility fracture of the lumbar spine after a fall.",
        "rule out an osteoporotic vertebral fracture after a fall.",
        "evaluate for a vertebral fracture after a fall in a patient with osteoporosis."),
    "question:surgery": ("guide surgical planning: findings will decide the spine surgery "
                         "referral.", "decide whether to proceed with surgical consultation.",
                         "plan surgery: findings will guide the spine surgery referral.",
                         "inform the decision on referral for spine surgery.",
                         "guide the spine surgery referral.",
                         "determine candidacy for spinal surgery."),
    "question:injection": ("guide injection planning: findings will direct an epidural steroid "
                           "injection.", "decide whether to proceed with a spinal injection.",
                           "plan an epidural steroid injection: findings will guide the level.",
                           "inform the decision on an epidural steroid injection.",
                           "guide the target level for a spinal injection.",
                           "determine candidacy for an epidural injection."),
    "question:disc": ("assess for disc herniation with nerve root compression.",
                      "evaluate for a herniated disc compressing a nerve root.",
                      "assess for a disc herniation causing radiculopathy.",
                      "evaluate for nerve root impingement from a herniated disc.",
                      "rule out a herniated disc with nerve root compression.",
                      "assess for lumbar disc herniation as the cause of sciatica."),
    "question:degenerative": (
        "assess for degenerative disc disease as the cause of persistent low back pain.",
        "evaluate for degenerative disc disease.",
        "assess the extent of degenerative disc disease.",
        "evaluate for degenerative disc disease or facet arthropathy.",
        "assess for degenerative disc disease causing chronic low back pain.",
        "characterize degenerative disc disease of the lumbar spine."),
    "img:none": ("Prior lumbar imaging: none.", "Previous lumbar MRI: none.",
                 "No prior lumbar spine imaging.",
                 "Prior imaging of the lumbar spine: none on file.",
                 "No previous MRI of the lumbar spine.",
                 "First lumbar MRI; no prior lumbar imaging.",
                 "Prior lumbar MRI: none.", "No prior imaging of the lumbar spine on record."),
    "img:prior": ("Prior lumbar imaging: MRI lumbar spine, {d:%B %Y}.",
                  "Previous lumbar MRI: {d:%B %Y}.", "Prior MRI of the lumbar spine, {d:%B %Y}.",
                  "Last lumbar MRI: {d:%B %Y}.", "Prior imaging: MRI L-spine, {d:%b %Y}.",
                  "Lumbar spine MRI previously done in {d:%B %Y}.",
                  "Prior lumbar spine MRI ({d:%B %Y}).",
                  "Previous imaging: lumbar MRI, {d:%B %Y}."),
    # The NM-ORD meanings are the catalog's (templates.py): unsigned, and signed but undated.
    "sig:signed": ("Signed and dated {d} by the ordering physician.",
                   "Electronically signed by the ordering physician on {d}.",
                   "Ordering physician signature: {d}.",
                   "E-signed {d:%m/%d/%Y} by the ordering physician.",
                   "Signed: ordering physician, {d}.",
                   "Authenticated by the ordering physician on {d:%B} {d.day}, {d.year}.",
                   "Physician signature on file, dated {d}.",
                   "Signature: ordering physician ({d})."),
    "sig:NM-ORD-01": ("Order entered {d}; signature pending.",
                      "Pending physician signature (order created {d}).",
                      "Order placed {d}, not yet signed.", "Awaiting signature; entered {d}.",
                      "Unsigned order, entered {d}.",
                      "Order created {d}; awaiting physician signature.",
                      "Signature: pending (order date {d}).",
                      "Not yet signed by the ordering physician; entered {d}."),
    "sig:NM-ORD-02": ("Signed by the ordering physician; date not recorded.",
                      "Electronically signed; no date on the order.", "Signature on file, undated.",
                      "Signed (date missing).",
                      "Electronically signed; signature date not recorded.",
                      "Signed by the ordering physician (no date).",
                      "Physician signature on file; date blank.",
                      "Signature: ordering physician; date not entered."),
    # The order's red-flag field (D-036): a whole-list denial, so under rubric v1 (Q18, "or the
    # order's red-flag field") it refutes every red-flag leaf. Wordings built on "red flag" and
    # wordings without it are dealt separately, so each bank has both kinds.
    "screen_rf": ("Red-flag screen: negative.", "Red flags: none identified on history and exam.",
                  "Red-flag symptoms and signs: none.", "Red flag review: none present."),
    "screen_other": ("Warning signs of serious spinal pathology: none.",
                     "Alarm features (cancer, infection, fracture, cauda equina): none.",
                     "Screen for serious spinal pathology: negative.",
                     "Alarm symptoms: none reported or found on exam."),
}  # fmt: skip


def deal(slot: str, wordings: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    """A value's wordings dealt into banks A and B, by a seeded hash of each wording, so the
    deal doesn't depend on the list's order."""
    ranked = sorted(wordings, key=lambda w: hashlib.sha256(f"{DEAL_SEED}:{slot}:{w}".encode())
                    .hexdigest())  # fmt: skip
    return {"A": tuple(ranked[0::2]), "B": tuple(ranked[1::2])}


BANKS = {slot: deal(slot, w) for slot, w in WORDINGS.items()}
# Clinical questions that only characterize a diagnosis already established: C10 reads them
# NOT_DOCUMENTED (D-040; labels/silver.py). The deal puts both in bank A only.
ESTABLISHED_QUESTIONS = tuple(
    w
    for w in WORDINGS["question:degenerative"]
    if w.startswith(("characterize", "assess the extent"))
)

# The layout: a fielded form (one line per field) or one prose paragraph, with the fields in one
# of LINE_ORDERS. The header comes first and the signature last, as on a real order.
PROSE_RATE = 0.30
LINE_ORDERS = (("study", "indication", "by", "question", "screen", "img"),
               ("study", "by", "indication", "question", "screen", "img"),
               ("by", "study", "indication", "question", "screen", "img"),
               ("study", "indication", "question", "screen", "img", "by"))  # fmt: skip
# The red-flag field goes on SCREEN_RATE of the cases planned with no red flag whose notes
# screen for red flags (RF NOT_MET). The draw is the one used Oct 30-31 (salt "rf_screen"), so
# the same cases carry it: 130 of 280 dev cases, 94 of the 200 silver ones (D-036).
SCREEN_RATE = 0.70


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
    layout: str = "form"  # "form" or "prose"
    screened: bool = False  # the order carries the red-flag field


def _pick(case_id: str, salt: str, options) -> str:
    return options[int(hashlib.sha256(f"{case_id}:{salt}".encode()).hexdigest(), 16)
                   % len(options)]  # fmt: skip


def omit_draw(case_id: str, concept: str) -> bool:
    """The seeded, per-case omission draw: about OMIT_RATE of cases, independent per line."""
    h = int(hashlib.sha256(f"{case_id}:omit:{concept}".encode()).hexdigest(), 16)
    return h / 2**256 < OMIT_RATE


def screen_draw(case_id: str) -> bool:
    """The seeded, per-case draw for the red-flag field: about SCREEN_RATE of the eligible
    cases, independent of the omission and layout draws."""
    h = int(hashlib.sha256(f"{case_id}:rf_screen".encode()).hexdigest(), 16)
    return h / 2**256 < SCREEN_RATE


def screen_line(case_id: str, partition: str) -> str:
    b = bank(partition)
    return _pick(case_id, "rf_screen_line", BANKS["screen_rf"][b] + BANKS["screen_other"][b])


def bank(partition: str) -> str:
    if partition not in BANK_OF:
        raise ValueError(f"unknown partition {partition!r}")
    return BANK_OF[partition]


def wording(case_id: str, partition: str, slot: str) -> str:
    """This case's wording of a value, from its partition's bank."""
    return _pick(case_id, slot, BANKS[slot][bank(partition)])


def layout(case_id: str) -> tuple[str, tuple[str, ...]]:
    """The seeded per-case layout: form or prose, and the field order. Independent of the
    partition, so both banks get the same mix."""
    h = int(hashlib.sha256(f"{case_id}:layout".encode()).hexdigest(), 16)
    return ("prose" if h / 2**256 < PROSE_RATE else "form"), _pick(case_id, "line_order",
                                                                   LINE_ORDERS)  # fmt: skip


def question(case_id: str, partition: str, facts: cohort.PatientFacts, tx_status: str) -> str:
    if facts.red_flags:
        kind = sorted(facts.red_flags)[0]
    elif tx_status == "MET" and facts.treatment in ("surgery", "injection"):
        kind = facts.treatment
    else:
        kind = "disc" if facts.radicular else "degenerative"
    text = wording(case_id, partition, f"question:{kind}")
    labels = BANKS["question_label"][bank(partition)] + BANKS["question_lead"][bank(partition)]
    label = _pick(case_id, "question_label", labels)
    return f"{label} {text[0].upper()}{text[1:]}" if label.endswith(":") else f"{label} {text}"


def imaging_line(case_id: str, partition: str, facts: cohort.PatientFacts) -> str:
    if facts.prior_mri is None:
        return wording(case_id, partition, "img:none")
    return wording(case_id, partition, "img:prior").format(d=facts.prior_mri)


def build(case_id: str, partition: str, facts: cohort.PatientFacts, *, tx_status: str,
          variant: str, notes_text: str, record_docs: list[Document],
          rf_status: str) -> Order:  # fmt: skip
    """The order document, its spans and the IMG/PURPOSE statuses. `notes_text` is every note
    of the case, `record_docs` its rendered record, `rf_status` the plan's RF status. Wordings
    come from the partition's bank.

    The red-flag field goes only on a case with no red flag whose notes screen for red flags
    (RF planned NOT_MET), so it never contradicts a note, and a case planned silent on red
    flags stays silent."""
    d: date = facts.requested_on
    sig = wording(case_id, partition, f"sig:{variant}").format(d=d)
    by = wording(case_id, partition, "ordered_by")
    q = question(case_id, partition, facts, tx_status)
    img = imaging_line(case_id, partition, facts)
    omitted = []
    if omit_draw(case_id, "PURPOSE") and not PURPOSE_CUE.search(notes_text):
        omitted.append("PURPOSE")
    if omit_draw(case_id, "IMG") and not IMG_CUE.search(notes_text):
        omitted.append("IMG")
    screened = not facts.red_flags and rf_status == "NOT_MET" and screen_draw(case_id)
    screen = screen_line(case_id, partition)
    indication = "sciatica" if facts.radicular else "low back pain"
    fields = {"study": wording(case_id, partition, "study"),
              "indication": wording(case_id, partition, "indication").format(x=indication),
              "by": by, "question": None if "PURPOSE" in omitted else q,
              "screen": screen if screened else None,
              "img": None if "IMG" in omitted else img}  # fmt: skip
    style, line_order = layout(case_id)
    body = [fields[k] for k in line_order if fields[k] is not None]
    lines = [wording(case_id, partition, "header"), *(body if style == "form" else
                                                      [" ".join(body)]), sig]  # fmt: skip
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
    return Order(doc, spans, status, omitted, style, screened)


# --- rebuilding committed cases (no model calls) --------------------------------------------


def _code_written(p: Mapping, order_id: str, exam_ids: set[str]) -> bool:
    """A span code writes after the notes: the order's, the exam result's, the onset citation."""
    return (p["document_id"] == order_id or p["document_id"] in exam_ids
            or p["concept"] in ("ORD", *ORDER_CONCEPTS) or p["item"] == "CONS-onset")  # fmt: skip


def rebuild_case(case: dict, record: dict, facts: cohort.PatientFacts) -> tuple[dict, dict]:
    """The case with its code-written parts rebuilt: the order document, and the record's
    additions (record_extras: the weakness exam result, the onset citation), with their spans.
    Every other document and span is left exactly as it was."""
    from policylens.data.notes import record_extras as rx

    docs = [Document.model_validate(d) for d in case["documents"]]
    old = [d for d in docs if d.source == "imaging_order"]
    if len(old) != 1:
        raise ValueError(f"{case['case_id']}: expected one imaging order, found {len(old)}")
    old_exam = {d.document_id for d in docs if rx.is_exam_document(d)}
    docs = [d for d in docs if d.document_id not in old_exam]
    notes = "\n".join(d.text for d in docs if d.kind == "note" and d.source != "imaging_order")
    record_docs = [d for d in docs if d.kind == "fhir_resource"]
    variant = next((t for t in record["near_miss"] if t.startswith("NM-ORD-")), "signed")
    o = build(case["case_id"], record["partition"], facts, tx_status=record["status"]["TX"],
              variant=variant, notes_text=notes, record_docs=record_docs,
              rf_status=record["status"]["RF"])  # fmt: skip
    ex = rx.extras(case["case_id"], facts, notes, record_docs, record["status"]["CONS"])
    last_record = max(i for i, d in enumerate(docs) if d.kind == "fhir_resource")
    docs = docs[: last_record + 1] + ex.documents + docs[last_record + 1 :]
    new_case = dict(case, documents=[json.loads((o.doc if d is old[0] else d).model_dump_json())
                                     for d in docs])  # fmt: skip
    # The old order's spans go (the red-flag field's among them), and so do the old extras'.
    keep = [p for p in record["planted"]
            if not _code_written(p, old[0].document_id, old_exam)]  # fmt: skip
    new = [vars(s) for s in o.spans] + [vars(s) for s in ex.spans]
    new_record = dict(record, planted=keep + new,
                      status={**record["status"], **o.status}, order_omitted=o.omitted,
                      order_layout=o.layout, order_screened=o.screened)  # fmt: skip
    return new_case, new_record


def check_rebuild(old_case: dict, old_rec: dict, new_case: dict, new_rec: dict) -> list[str]:
    """What a rebuild broke, as check names only (never case text): every document but the
    code-written ones (the order, the exam result), every span outside them but the onset
    citation, and every status are unchanged, and every span passes stage 1."""

    def outside(case, rec):
        order_id = next(d["document_id"] for d in case["documents"]
                        if d["source"] == "imaging_order")  # fmt: skip
        exam = {
            d["document_id"]
            for d in case["documents"]
            if d["kind"] == "fhir_resource" and d["source"].startswith("Observation/strength-")
        }
        docs = [d for d in case["documents"] if d["document_id"] != order_id
                and d["document_id"] not in exam]  # fmt: skip
        spans = sorted(json.dumps(p, sort_keys=True) for p in rec["planted"]
                       if p["document_id"] != order_id and p["document_id"] not in exam
                       and p["item"] != "CONS-onset")  # fmt: skip
        return docs, spans

    old_docs, old_spans = outside(old_case, old_rec)
    new_docs, new_spans = outside(new_case, new_rec)
    problems = []
    if new_docs != old_docs:
        problems.append("other documents changed")
    if new_spans != old_spans:
        problems.append("spans outside the order changed")
    if any(new_rec["status"].get(k) != v for k, v in old_rec["status"].items()):
        problems.append("a status changed")
    docs = [Document.model_validate(d) for d in new_case["documents"]]
    by_id = {d.document_id: d for d in docs}
    for p in new_rec["planted"]:
        d, s, e = by_id.get(p["document_id"]), p["start_char"], p["end_char"]
        if d is None or d.text[s:e] != p["quote"] or check_span(d.span(s, e), docs) is not None:
            problems.append("a span fails stage 1")
            break
    return problems


def rebuild_files(cases_path, rec_path, cohort_dir) -> tuple[list, list[dict], Counter]:
    """Every case in a partition's file rebuilt and checked, nothing written: (cases, records,
    {check name: number of cases that failed it}). Bundles are opened for its patients only."""
    from policylens.data.notes import generate as g
    from policylens.schemas import PARequest

    records = {r["case_id"]: r for r in g.read_records(rec_path)}
    cases = [json.loads(x) for x in cases_path.read_text(encoding="utf-8").splitlines() if x]
    wanted = {c["patient_id"] for c in cases}
    rows = {}
    for line in (cohort_dir / "facts.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["patient_id"] in wanted:  # this partition's patients only
            rows[row["patient_id"]] = row
    out_cases, out_records, failed = [], [], Counter()
    for c in cases:
        facts = cohort.facts(cohort.load(cohort_dir / rows[c["patient_id"]]["bundle"]))
        old = records[c["case_id"]]
        try:
            nc, nr = rebuild_case(c, old, facts)
        except ValueError:  # named by count only: the holdout's output never names a case
            failed["a case could not be rebuilt"] += 1
            continue
        failed.update(check_rebuild(c, old, nc, nr))
        out_cases.append(PARequest.model_validate(nc))
        out_records.append(nr)
    return out_cases, out_records, failed


def _summary(name: str, records: list[dict]) -> str:
    omitted = sum(bool(r["order_omitted"]) for r in records)
    prose = sum(r["order_layout"] == "prose" for r in records)
    screened = sum(r["order_screened"] for r in records)
    return (f"{name}: {len(records)} orders rebuilt, {omitted} with an omitted line, {prose} in "
            f"prose, {screened} with the red-flag field; every other document, span and status "
            f"unchanged")  # fmt: skip


def rebuild_holdout(cases_path, rec_path, cohort_dir, *, environ=os.environ, out=print) -> None:
    """The holdout's orders rebuilt from its committed files (G1), by a person in their own
    terminal. It refuses inside Claude Code and without POLICYLENS_LLM_OFFLINE, backs up both
    files beside themselves (inside the guarded directory) before writing, writes nothing if
    any check fails, and prints counts only, never a case ID or text (D-031)."""
    from policylens.data import cases as case_io
    from policylens.data.notes import generate as g

    if environ.get("CLAUDECODE"):
        raise SystemExit("this rewrites the holdout: run it in your own terminal (D-031)")
    if environ.get("POLICYLENS_LLM_OFFLINE", "") in ("", "0"):
        raise SystemExit("set POLICYLENS_LLM_OFFLINE=1, so that no model can be called")
    missing = [p.name for p in (cases_path, rec_path) if not p.exists()]
    if missing:
        raise SystemExit(f"no {missing} yet: generate the holdout first")
    cases, records, failed = rebuild_files(cases_path, rec_path, cohort_dir)
    if failed:
        raise SystemExit(f"holdout rebuild stopped, nothing written: {dict(sorted(failed.items()))}"
                         " (cases per failed check)")  # fmt: skip
    for p in (cases_path, rec_path):
        backup = p.with_name(p.name + ".pre-g1")
        if not backup.exists():  # a rerun keeps the first backup, the generated original
            shutil.copy2(p, backup)
    case_io.write_holdout_cases(cases, root=cases_path.parent)
    g.write_records(rec_path, records)
    out(_summary("holdout", records))


def main(argv=None) -> None:
    from policylens.data import cases as case_io
    from policylens.data import splits
    from policylens.data.notes import generate as g

    ap = argparse.ArgumentParser(description="Rebuild the imaging orders of a partition")
    ap.add_argument("--partition", required=True, choices=splits.PARTITIONS)
    a = ap.parse_args(argv)
    if a.partition == "holdout":
        rebuild_holdout(case_io.holdout_path(), g.record_path("holdout"), g.COHORT_DIR)
        return
    cases, records, failed = rebuild_files(case_io.dev_path(a.partition),
                                           g.record_path(a.partition), g.COHORT_DIR)  # fmt: skip
    if failed:
        raise SystemExit(f"{a.partition} rebuild stopped, nothing written: {dict(failed)}")
    case_io.write_dev_cases(a.partition, cases)
    g.write_records(g.record_path(a.partition), records)
    print(_summary(a.partition, records))


if __name__ == "__main__":
    main()
