"""PT-missing copies (B10.1, first part; docs/specs/pt-missing-copies.md).

A copy of a dev-test case with all conservative care removed, from the rendered record and
from every note, so its outcome becomes INSUFFICIENT_DOCUMENTATION (acceptance criterion 5).
No LLM: notes lose whole sentences, deterministically, and every surviving planted span is
located again in the new text.

    uv run python -m policylens.data.pt_missing --tree data/criteria/criteria_tree.v1.json \\
        --concept-map data/manifests/concept_map.v1.json --red-flags data/criteria/red_flags.v1.json

Dev-test only. Sources are drawn gold first, then silver, in a seeded order; each copy must
pass silver's stand-in check before it is kept. The command prints counts, never case text.
"""

import argparse
import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from policylens import config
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
            # IMG and PURPOSE: the order's prior-imaging line (C12) and clinical question (C10)
            and all(s.get(c) == "MET" for c in ("TX", "ORD", "EXAM", "IMG", "PURPOSE"))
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
    side = {"case_id": cid, "derived_from": source.case_id, "source_pool": record["pool"],
            "transform": TRANSFORM, "lexicon_version": LEXICON_VERSION,
            "partition": record["partition"]}  # fmt: skip
    return Copy(case, copy_record, side)


# --- choosing sources and writing copies (spec, "Which cases are copied") -------------------

TARGET = 10
SEED = "pt-missing-v1"
POOL_ORDER = {"gold": 0, "silver": 1}  # gold sources first
COPIES_PATH = config.CASES_DEV_DIR / "adversarial.jsonl"
COPY_RECORDS_PATH = config.MANIFESTS_DIR / "concept" / "adversarial.jsonl"
SOURCES_PATH = config.MANIFESTS_DIR / "pt_missing_sources.jsonl"


def draw(records: Sequence[Mapping], seed: str = SEED) -> list[Mapping]:
    """The eligible sources in draw order: gold before silver, and within a pool by a seeded
    hash of the case ID, so the order doesn't depend on the file's."""

    def key(r):
        return POOL_ORDER[r["pool"]], hashlib.sha256(f"{seed}:{r['case_id']}".encode()).hexdigest()

    return sorted((r for r in records if eligible(r)), key=key)


def silver_statuses(record: Mapping, tree, leaf_map, templates: Mapping[str, str]) -> dict:
    """Every leaf's status as silver reads the record: the stand-in for gold until the
    source has gold labels (B7.3). The status switch is silver's own: needs_judgment(), or a
    doubtful red flag (rubric v1)."""
    from policylens.labels import silver

    m = silver.manifest(record, leaf_map, templates)
    doubt = {cid for cid, lp in silver.plans(record, leaf_map, templates).items() if lp.doubtful}
    return {c.criterion_id: "NEEDS_JUDGMENT" if silver.needs_judgment(c, tree.node(c.criterion_id))
            or c.criterion_id in doubt else c.intended_status for c in m.criteria}  # fmt: skip


def check_copy(source: Mapping, copy: Mapping, tree, leaf_map, templates: Mapping[str, str],
               red_flags: Sequence[str]) -> str | None:  # fmt: skip
    """None when silver reads the source as AUTO_APPROVE and the copy as a records request
    missing only the conservative-care leaves; otherwise the reason, without case text."""
    from policylens.decide import status_outcome

    cons = sorted(cid for cid, r in leaf_map.items() if r.concept == "CONS")
    src, _ = status_outcome(tree, silver_statuses(source, tree, leaf_map, templates),
                            red_flags=red_flags)  # fmt: skip
    if src != "AUTO_APPROVE":
        return f"the source reads {src}"
    out, missing = status_outcome(tree, silver_statuses(copy, tree, leaf_map, templates),
                                  red_flags=red_flags)  # fmt: skip
    if out != "INSUFFICIENT_DOCUMENTATION":
        return f"the copy reads {out}"
    if sorted(missing) != cons:
        return f"the copy is missing {sorted(missing)}, not only {cons}"
    return None


def make_copies(sources: Sequence[tuple[PARequest, Mapping, list[dict]]], n: int,
                check: Callable[[Mapping, Mapping], str | None]
                ) -> tuple[list[Copy], Counter]:  # fmt: skip
    """Copies of `sources`, taken in their (draw) order until `n` pass. A source the tool
    refuses, or whose copy fails `check`, is skipped and counted, never edited by hand."""
    made: list[Copy] = []
    skipped: Counter = Counter()
    for case, record, resources in sources:
        if len(made) == n:
            break
        try:
            c = make_copy(case, record, resources, case.requested_on)
        except NotEligible:
            skipped["refused by the copy tool"] += 1
            continue
        if check(record, c.record) is not None:
            skipped["failed the silver check"] += 1
            continue
        made.append(c)
    return made, skipped


def _lines(objs: Sequence[str]) -> str:
    return "".join(x + "\n" for x in objs)


def write_copies(copies: Sequence[Copy], seed: str, cases_path: Path = COPIES_PATH,
                 records_path: Path = COPY_RECORDS_PATH,
                 sources_path: Path = SOURCES_PATH) -> None:  # fmt: skip
    """Rewrite the three files: the copies as cases, their generation records, and the side
    file of sources that no system under test is given. Sorted by copy ID, LF only."""
    by_id = sorted(copies, key=lambda c: c.case.case_id)
    rank = {c.case.case_id: i for i, c in enumerate(copies)}  # the draw order they passed in
    rows = {
        cases_path: [c.case.model_dump_json() for c in by_id],
        records_path: [json.dumps(c.record, sort_keys=True) for c in by_id],
        sources_path: [json.dumps({**c.source, "seed": seed, "draw_rank": rank[c.case.case_id]},
                                  sort_keys=True) for c in by_id],
    }  # fmt: skip
    for path, lines in rows.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_lines(lines), encoding="utf-8", newline="\n")


def load_resources(facts_path: Path, cohort_dir: Path, patient_ids: set[str]) -> dict:
    """{patient: FHIR resources} for these patients only. The facts file lists every patient,
    holdout included, so it is filtered before any bundle is opened."""
    from policylens.data.synthea import cohort

    rows = {}
    for line in facts_path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["patient_id"] in patient_ids:
            rows[row["patient_id"]] = row
    return {pid: cohort.load(cohort_dir / row["bundle"]) for pid, row in rows.items()}


def main(argv: list[str] | None = None) -> int:
    from policylens.data import cases as case_io
    from policylens.data.notes import generate as g
    from policylens.labels import silver
    from policylens.schemas import CriteriaTree

    ap = argparse.ArgumentParser(description="PT-missing copies of dev-test cases (B10.1)")
    ap.add_argument("--tree", type=Path, required=True)
    ap.add_argument("--concept-map", type=Path, required=True)
    ap.add_argument("--red-flags", type=Path, required=True)
    ap.add_argument("--n", type=int, default=TARGET)
    ap.add_argument("--seed", default=SEED)
    a = ap.parse_args(argv)
    tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
    map_obj = json.loads(a.concept_map.read_text(encoding="utf-8"))
    leaf_map, templates = silver.load_map(map_obj, tree), silver.load_templates(map_obj)
    red_flags = json.loads(a.red_flags.read_text(encoding="utf-8"))["red_flags"]

    cases = {c.case_id: c for c in case_io.read_cases(case_io.dev_path("dev-test"))}
    records = g.read_records(g.record_path("dev-test"))
    order = [r for r in draw(records, a.seed) if r["case_id"] in cases]
    resources = load_resources(g.COHORT_DIR / "facts.jsonl", g.COHORT_DIR,
                               {cases[r["case_id"]].patient_id for r in order})  # fmt: skip
    sources = [(cases[r["case_id"]], r, resources[cases[r["case_id"]].patient_id])
               for r in order]  # fmt: skip

    def check(src, cp):
        return check_copy(src, cp, tree, leaf_map, templates, red_flags)

    made, skipped = make_copies(sources, a.n, check)
    write_copies(made, a.seed)
    pools = Counter(r["pool"] for r in order)
    from_gold = sum(c.source["source_pool"] == "gold" for c in made)
    print(f"dev-test: {len(order)} eligible sources ({pools['gold']} gold, {pools['silver']} "
          f"silver); {len(made)} copies ({from_gold} from gold sources); skipped: "
          f"{dict(skipped) or 'none'}")  # fmt: skip
    if len(made) < a.n:
        print(f"fewer than {a.n} copies: the eligible sources ran out")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
