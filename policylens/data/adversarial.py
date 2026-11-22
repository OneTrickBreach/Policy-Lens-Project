"""The adversarial fragmented-care pool (B10.1; docs/specs/adversarial-subset.md, D-060).

Copies of dev-test cases with one part of the chart removed, made by code (no LLM call):

- T1 `pt-missing-v1`: conservative care, from the record and every note (`pt_missing.py`);
- T2 `imaging-missing-v1`: the outside prior imaging, i.e. the order's imaging line and every
  note sentence about prior imaging, so C12 is NOT_DOCUMENTED and the case asks for records;
- T3 `question-missing-v1`: the referring clinician's record of what the MRI decides, i.e. the
  order's clinical question, every note sentence of the plan that waits on the MRI, and the
  sentence of silver's V4 plan span (D-044: on the conservative path, the visit note's plan
  sentence is C10's evidence when the order has no question; Track A, Nov 19), so C10 is
  NOT_DOCUMENTED. On either path;
- T3's "doesn't over-ask" copy `question-kept-v1`: the cue's note sentences only, with the
  order's question kept, so the case stays approvable. Red-flag path only.

    uv run python -m policylens.data.adversarial --tree data/criteria/criteria_tree.v1.json \\
        --concept-map data/manifests/concept_map.v1.json --red-flags data/criteria/red_flags.v1.json

Every eligible dev-test source is copied, gold first, then silver, in a seeded order per
transform. A copy the tool refuses, or that fails silver's stand-in check, is dropped and
counted, never edited by hand. The command rewrites the pool's three files and prints counts.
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

from policylens.data import pt_missing as pm
from policylens.data.notes import order as o
from policylens.data.splits import case_id as make_case_id
from policylens.fhir import render
from policylens.schemas import Document, PARequest, canonical_text

CUES_VERSION = "1"  # the order generator's own cues (data/notes/order.py), never widened


@dataclass(frozen=True)
class Transform:
    name: str
    concept: str  # the generation record's concept whose evidence is removed
    cue: re.Pattern  # a note sentence about that concept
    keep_order: bool  # True: the order's line stays, only the notes lose the sentences
    path: str | None  # "RF": red-flag-path sources only; None: either path
    outcome: str  # silver's reading of the copy
    missing: tuple[str, ...]  # its missing list
    plan_sentence: bool = False  # also cut the sentence of silver's V4 plan span (C10, D-044)


T2 = Transform("imaging-missing-v1", "IMG", o.IMG_CUE, False, None,
               "INSUFFICIENT_DOCUMENTATION", ("C12.first_lumbar_mri",))  # fmt: skip
T3 = Transform("question-missing-v1", "PURPOSE", o.PURPOSE_CUE, False, None,
               "INSUFFICIENT_DOCUMENTATION", ("C10.treatment_change",),
               plan_sentence=True)  # fmt: skip
T3_KEPT = Transform("question-kept-v1", "PURPOSE", o.PURPOSE_CUE, True, "RF",
                    "AUTO_APPROVE", ())  # fmt: skip
ORDER_TRANSFORMS = (T2, T3, T3_KEPT)
T1_EXPECTED = ("INSUFFICIENT_DOCUMENTATION",)  # its missing list is the CONS leaves (pt_missing)


def red_flag_path(record: Mapping) -> bool:
    """Approvable through a present red flag, before silver's check: RF, the order, the prior
    imaging and the clinical question MET."""
    s = record["status"]
    return s.get("RF") == "MET" and all(s.get(c) == "MET" for c in ("ORD", "IMG", "PURPOSE"))


def eligible(record: Mapping, t: Transform) -> bool:
    """From the source's generation record (spec, "Which sources"): a dev-test gold or silver
    case, approvable through conservative care (T1's rule) or a red flag, with the concept MET
    by the order's line, and neither a contradiction nor a vague duration."""
    if record["partition"] != "dev-test" or record["pool"] not in ("gold", "silver"):
        return False
    if {"CONTRADICTION", "VAGUE"} & set(record["hard"]):
        return False
    if record["status"].get(t.concept) != "MET":
        return False
    if t.path == "RF":
        return red_flag_path(record)
    return pm.eligible(record) or red_flag_path(record)


def draw(records: Sequence[Mapping], t: Transform) -> list[Mapping]:
    """Eligible sources in draw order: gold first, then a seeded hash of the case ID (as
    pt_missing.draw orders T1's, seeded with the transform's name)."""

    def key(r):
        h = hashlib.sha256(f"{t.name}:{r['case_id']}".encode()).hexdigest()
        return pm.POOL_ORDER[r["pool"]], h

    return sorted((r for r in records if eligible(r, t)), key=key)


# --- the copy ------------------------------------------------------------------------------


def sentence_cuts(text: str, cue: re.Pattern) -> list[tuple[int, int]]:
    """The (start, end) of every sentence the cue matches, as pt_missing drops sentences: the
    space before a sentence stays with the one before it, the spaces after it go with it."""
    cuts = []
    for mm in pm.SENTENCE.finditer(text):
        s, e = mm.span()
        while s < e and text[s] == " ":
            s += 1
        if s == e or not cue.search(text[s:e]):
            continue
        while e < len(text) and text[e] == " ":
            e += 1
        cuts.append((s, e))
    return cuts


def sentence_around(text: str, start: int, end: int) -> tuple[int, int]:
    """The sentence (or sentences) holding [start, end), cut as `sentence_cuts` cuts."""
    cuts = []
    for mm in pm.SENTENCE.finditer(text):
        s, e = mm.span()
        while s < e and text[s] == " ":
            s += 1
        if s == e or e <= start or s >= end:
            continue
        while e < len(text) and text[e] == " ":
            e += 1
        cuts.append((s, e))
    if not cuts:
        raise ValueError("no sentence holds the span")
    return cuts[0][0], cuts[-1][1]


def merged(cuts: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """Cuts sorted, with overlapping or touching ones joined, so `cut` and `shift` see each
    character once."""
    out: list[tuple[int, int]] = []
    for s, e in sorted(cuts):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def v4_plan_spans(record: Mapping, source: PARequest) -> list[dict]:
    """Silver's V4 plan spans (labels/silver.py, `_clinical_question`): a supporting TX span in
    a note, not the order, whose quote waits on the MRI. Silver cites it for C10."""
    from policylens.labels import silver

    notes = {d.document_id for d in source.documents
             if d.kind == "note" and d.source != "imaging_order"}  # fmt: skip
    return [p for p in record["planted"] if p["concept"] == "TX" and p["role"] == "SUPPORTING"
            and p["document_id"] in notes and silver.MRI_WAIT.search(p["quote"])]  # fmt: skip


def field_cut(text: str, start: int, end: int) -> tuple[int, int]:
    """An order field at [start, end), with its separator: its own line in a form order, one
    joining space in a prose order."""
    if end < len(text) and text[end] == "\n" and (start == 0 or text[start - 1] == "\n"):
        return start, end + 1
    if start > 0 and text[start - 1] == " ":
        return start - 1, end
    if end < len(text) and text[end] == " ":
        return start, end + 1
    return start, end


def cut(text: str, cuts: Sequence[tuple[int, int]]) -> str:
    out, last = [], 0
    for s, e in sorted(cuts):
        out.append(text[last:s])
        last = e
    return "".join(out) + text[last:]


def shift(pos: int, cuts: Sequence[tuple[int, int]]) -> int:
    return pos - sum(e - s for s, e in cuts if e <= pos)


def make_copy(source: PARequest, record: dict, resources: list[dict], requested_on: date,
              t: Transform) -> pm.Copy:  # fmt: skip
    """One copy of `source` by transform `t`; NotEligible when it can't be made cleanly."""
    if not eligible(record, t):
        raise pm.NotEligible(f"{source.case_id}: not an eligible source")
    if source.split != "dev":
        raise pm.NotEligible(f"{source.case_id}: only dev cases are copied")
    cid = make_case_id(source.patient_id, salt=f":{t.name}")
    docs = render.render_case(resources, cid, requested_on)
    if t.concept == "IMG" and any(d.text.startswith(o.PRIOR_MRI_LINE) for d in docs):
        raise pm.NotEligible(f"{source.case_id}: the record shows a prior lumbar MRI")
    removed = [p for p in record["planted"] if p["concept"] == t.concept]
    order_ids = {d.document_id for d in source.documents if d.source == "imaging_order"}
    in_order = [p for p in removed if p["document_id"] in order_ids and p["role"] == "SUPPORTING"]
    if len(order_ids) != 1 or len(in_order) != 1 or len(removed) != 1:
        raise pm.NotEligible(f"{source.case_id}: {t.concept} isn't the order's one line")
    cuts_by_doc: dict[str, list[tuple[int, int]]] = {}
    note_cuts = 0
    for d in source.documents:
        if d.kind != "note":
            continue
        if d.document_id in order_ids:
            p = in_order[0]
            cuts_by_doc[d.document_id] = [] if t.keep_order else [
                field_cut(d.text, p["start_char"], p["end_char"])]  # fmt: skip
        else:
            cuts_by_doc[d.document_id] = sentence_cuts(d.text, t.cue)
            note_cuts += len(cuts_by_doc[d.document_id])
    if t.keep_order and not note_cuts:
        raise pm.NotEligible(f"{source.case_id}: no note sentence to remove")
    plan = v4_plan_spans(record, source) if t.plan_sentence else []
    docs_by_id = {d.document_id: d for d in source.documents}
    for p in plan:  # the plan sentence goes, and its span with it
        cuts_by_doc[p["document_id"]].append(
            sentence_around(docs_by_id[p["document_id"]].text, p["start_char"], p["end_char"])
        )
    cuts_by_doc = {k: merged(v) for k, v in cuts_by_doc.items()}
    kept = [p for p in record["planted"]
            if (t.keep_order or p["concept"] != t.concept) and p not in plan]  # fmt: skip
    for p in kept:  # a cut may not touch any span that stays
        for s, e in cuts_by_doc.get(p["document_id"], []):
            if p["start_char"] < e and p["end_char"] > s:
                raise pm.NotEligible(f"{source.case_id}: a removed sentence holds {p['concept']}")
    new_by_old: dict[str, Document] = {}
    for d in source.documents:
        if d.kind != "note":
            continue
        text = cut(d.text, cuts_by_doc[d.document_id])
        if canonical_text(text) != text:
            raise pm.NotEligible(f"{source.case_id}: a cut changed the text's form")
        if not text.strip():
            raise pm.NotEligible(f"{source.case_id}: a note would be empty")
        owner = d.document_id.split(":")[1].replace(source.case_id, cid, 1)
        nd = Document.build(kind="note", owner_id=owner, text=text, source=d.source, case_id=cid)
        new_by_old[d.document_id] = nd
        docs.append(nd)
    for nd in new_by_old.values():  # nothing the transform removes survives
        if nd.source == "imaging_order" and t.keep_order:
            continue
        if t.cue.search(nd.text):
            raise pm.NotEligible(f"{source.case_id}: {t.concept} survives in {nd.source}")
    old_docs = {d.document_id: d for d in source.documents}
    planted = []
    for p in kept:
        old = old_docs[p["document_id"]]
        if old.kind == "note":
            target = new_by_old[old.document_id]
            cs = cuts_by_doc[old.document_id]
            start, end = shift(p["start_char"], cs), shift(p["end_char"], cs)
        else:  # a rendered line: the same line in the new rendering, as T1 finds it
            target = next((d for d in docs if d.kind == "fhir_resource" and p["quote"] in d.text),
                          None)  # fmt: skip
            if target is None:
                raise pm.NotEligible(f"{source.case_id}: {p['concept']} evidence lost")
            start = target.text.rindex(p["quote"])
            end = start + len(p["quote"])
        span = target.span(start, end)
        if span.quote != p["quote"]:
            raise pm.NotEligible(f"{source.case_id}: {p['concept']} evidence moved")
        planted.append({**p, "document_id": target.document_id, "start_char": span.start_char,
                        "end_char": span.end_char})  # fmt: skip
    case = PARequest(case_id=cid, patient_id=source.patient_id, pool="adversarial", split="dev",
                     procedure=source.procedure, requested_on=source.requested_on,
                     documents=docs, generator=dict(source.generator))  # fmt: skip
    status, omitted = dict(record["status"]), list(record.get("order_omitted", []))
    if not t.keep_order:
        status[t.concept] = "NOT_DOCUMENTED"
        omitted = sorted({*omitted, t.concept})
    copy_record = {**record, "case_id": cid, "pool": "adversarial", "status": status,
                   "planted": planted, "notes": [d.document_id for d in new_by_old.values()],
                   "order_omitted": omitted}  # fmt: skip
    side = {"case_id": cid, "derived_from": source.case_id, "source_pool": record["pool"],
            "transform": t.name, "lexicon_version": CUES_VERSION,
            "partition": record["partition"]}  # fmt: skip
    notes = {old: (nd.document_id, cuts_by_doc[old]) for old, nd in new_by_old.items()}
    return pm.Copy(case, copy_record, side, notes)


# --- silver's stand-in check, the draw and the files ------------------------------------------


def check_copy(source: Mapping, copy: Mapping, tree, leaf_map, templates: Mapping[str, str],
               red_flags: Sequence[str], outcome: str,
               missing: Sequence[str]) -> str | None:  # fmt: skip
    """None when silver reads the source as AUTO_APPROVE and the copy as `outcome` with
    exactly `missing`; otherwise the reason, without case text."""
    from policylens.decide import status_outcome

    src, _ = status_outcome(tree, pm.silver_statuses(source, tree, leaf_map, templates),
                            red_flags=red_flags)  # fmt: skip
    if src != "AUTO_APPROVE":
        return f"the source reads {src}"
    out, got = status_outcome(tree, pm.silver_statuses(copy, tree, leaf_map, templates),
                              red_flags=red_flags)  # fmt: skip
    if out != outcome:
        return f"the copy reads {out}"
    if sorted(got) != sorted(missing):
        return f"the copy is missing {sorted(got)}, not {sorted(missing)}"
    return None


Maker = Callable[[PARequest, dict, list[dict]], pm.Copy]
Check = Callable[[Mapping, Mapping], str | None]


def make_copies(sources: Sequence[tuple[PARequest, Mapping, list[dict]]], maker: Maker,
                check: Check, seed: str, n: int | None = None
                ) -> tuple[list[pm.Copy], Counter]:  # fmt: skip
    """Copies of `sources` in their draw order (until `n` pass, if given). A refused or
    failing copy is dropped and counted, never edited by hand. Each side row records the seed
    and the source's rank in the draw."""
    made: list[pm.Copy] = []
    skipped: Counter = Counter()
    for rank, (case, record, resources) in enumerate(sources):
        if n is not None and len(made) == n:
            break
        try:
            c = maker(case, record, resources)
        except pm.NotEligible:
            skipped["refused by the copy tool"] += 1
            continue
        if check(record, c.record) is not None:
            skipped["failed the silver check"] += 1
            continue
        c.source.update(seed=seed, draw_rank=rank)
        made.append(c)
    return made, skipped


def write_pool(copies: Sequence[pm.Copy], cases_path: Path = pm.COPIES_PATH,
               records_path: Path = pm.COPY_RECORDS_PATH,
               sources_path: Path = pm.SOURCES_PATH) -> None:  # fmt: skip
    """Rewrite the pool's three files, sorted by copy ID, LF only: the copies as cases, their
    generation records, and the side file no system under test is given."""
    by_id = sorted(copies, key=lambda c: c.case.case_id)
    if len({c.case.case_id for c in by_id}) != len(by_id):
        raise ValueError("two copies share a case ID")
    rows = {
        cases_path: [c.case.model_dump_json() for c in by_id],
        records_path: [json.dumps(c.record, sort_keys=True) for c in by_id],
        sources_path: [json.dumps(c.source, sort_keys=True) for c in by_id],
    }
    for path, lines in rows.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(x + "\n" for x in lines), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    from policylens.data import cases as case_io
    from policylens.data.notes import generate as g
    from policylens.labels import silver
    from policylens.schemas import CriteriaTree

    ap = argparse.ArgumentParser(description="The adversarial pool's copies (B10.1)")
    ap.add_argument("--tree", type=Path, required=True)
    ap.add_argument("--concept-map", type=Path, required=True)
    ap.add_argument("--red-flags", type=Path, required=True)
    a = ap.parse_args(argv)
    tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
    map_obj = json.loads(a.concept_map.read_text(encoding="utf-8"))
    leaf_map, templates = silver.load_map(map_obj, tree), silver.load_templates(map_obj)
    red_flags = json.loads(a.red_flags.read_text(encoding="utf-8"))["red_flags"]

    cases = {c.case_id: c for c in case_io.read_cases(case_io.dev_path("dev-test"))}
    records = [r for r in g.read_records(g.record_path("dev-test")) if r["case_id"] in cases]
    t1_order = [r for r in pm.draw(records) if "VAGUE" not in r["hard"]]
    orders = {t.name: draw(records, t) for t in ORDER_TRANSFORMS}
    patients = {cases[r["case_id"]].patient_id for rs in [t1_order, *orders.values()]
                for r in rs}  # fmt: skip
    resources = pm.load_resources(g.COHORT_DIR / "facts.jsonl", g.COHORT_DIR, patients)

    def sources(rs):
        return [(cases[r["case_id"]], r, resources[cases[r["case_id"]].patient_id]) for r in rs]

    def t1_check(src, cp):
        return pm.check_copy(src, cp, tree, leaf_map, templates, red_flags)

    runs = [
        (
            pm.TRANSFORM,
            sources(t1_order),
            lambda c, r, res: pm.make_copy(c, r, res, c.requested_on),
            t1_check,
            pm.SEED,
        )
    ]
    for t in ORDER_TRANSFORMS:

        def check(src, cp, t=t):
            return check_copy(src, cp, tree, leaf_map, templates, red_flags, t.outcome,
                              t.missing)  # fmt: skip

        def maker(c, r, res, t=t):
            return make_copy(c, r, res, c.requested_on, t)

        runs.append((t.name, sources(orders[t.name]), maker, check, t.name))
    made: list[pm.Copy] = []
    for name, srcs, maker, check, seed in runs:
        got, skipped = make_copies(srcs, maker, check, seed)
        made += got
        pools = Counter(r["pool"] for _, r, _ in srcs)
        print(f"{name}: {len(srcs)} eligible ({pools['gold']} gold, {pools['silver']} silver); "
              f"{len(got)} copies; dropped: {dict(skipped) or 'none'}")  # fmt: skip
    # every copy's manifest passes check_manifest and the status rules, or nothing is written
    silver.checked_manifests([c.record for c in made], leaf_map,
                             {c.case.case_id: c.case for c in made}, templates)  # fmt: skip
    write_pool(made)
    print(f"adversarial pool: {len(made)} copies; every manifest passes check_manifest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
