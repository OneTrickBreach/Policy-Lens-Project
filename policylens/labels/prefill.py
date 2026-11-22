"""Pre-filled sheets for the adversarial copies of gold sources (B10.1; docs/specs/
adversarial-subset.md, "Labeling the copies").

A copy of a gold source starts from the source's resolved gold labels (derive.resolve on
data/gold/dev.jsonl), moved onto the copy, for a person to confirm or correct:
- every gold span moves to its place in the copy: a note's spans by the copy's exact cuts,
  a rendered line's at the same offsets (the copy renders the same resource unchanged);
- the removed leaf is NOT_DOCUMENTED, with no evidence;
- a leaf whose gold span fell in removed text keeps its other spans but no status, so the
  person decides it again (the sheet can't be imported until they do);
- an over-ask copy removes no leaf, so every status is kept.

Each copy is rebuilt from its source by its transform and must equal the committed copy
byte for byte, so the cuts used are the ones that made it. Labels come from people (D-007):
nothing here decides a status; it carries the source's settled gold, which people wrote.
"""

import csv
import io
from collections.abc import Mapping, Sequence
from pathlib import Path

from policylens.data import adversarial as adv
from policylens.data import pt_missing as pm
from policylens.labels import sheets
from policylens.schemas import CriteriaTree, GoldLabel, PARequest

# The leaves each transform removes: its records request (data/adversarial.py)
REMOVED = {
    pm.TRANSFORM: ("C2.conservative_mgmt",),
    adv.T2.name: adv.T2.missing,
    adv.T3.name: adv.T3.missing,
    adv.T3_KEPT.name: (),
}
TRANSFORMS = {t.name: t for t in adv.ORDER_TRANSFORMS}


class PrefillError(ValueError):
    pass


def rebuild(copy_case: PARequest, side: Mapping, source: PARequest, record: dict,
            resources: list[dict]) -> pm.Copy:  # fmt: skip
    """The copy made again from its source, with its cuts; refused unless it equals the
    committed copy byte for byte."""
    t = side["transform"]
    if t == pm.TRANSFORM:
        made = pm.make_copy(source, record, resources, source.requested_on)
    elif t in TRANSFORMS:
        made = adv.make_copy(source, record, resources, source.requested_on, TRANSFORMS[t])
    else:
        raise PrefillError(f"{copy_case.case_id}: unknown transform {t}")
    if made.case.model_dump_json() != copy_case.model_dump_json():
        raise PrefillError(f"{copy_case.case_id}: rebuilt from {side['derived_from']}, it isn't "
                           "the committed copy")  # fmt: skip
    return made


def move(span, source: PARequest, copy: pm.Copy) -> tuple[str, int] | None:
    """(the copy's document ID, start) of a source span, or None if the copy removed it."""
    old = next(d for d in source.documents if d.document_id == span.document_id)
    docs = {d.document_id: d for d in copy.case.documents}
    if old.kind == "note":
        new_id, cuts = copy.notes[old.document_id]
        if any(span.start_char < e and span.end_char > s for s, e in cuts):
            return None
        start = adv.shift(span.start_char, cuts)
    else:  # rendered: the same resource, rendered unchanged, or removed with it
        new = next((d for d in copy.case.documents if d.kind == old.kind
                    and d.source == old.source), None)  # fmt: skip
        if new is None or new.text != old.text:
            return None
        new_id, start = new.document_id, span.start_char
    text = docs[new_id].text
    if text[start : start + len(span.quote)] != span.quote:
        raise PrefillError(f"{copy.case.case_id}: a moved span isn't verbatim in {new_id}")
    return new_id, start


def sheet(copy: pm.Copy, source: PARequest, gold: Mapping[str, GoldLabel],
          tree: CriteriaTree) -> tuple[str, list[tuple[str, int, int]]]:  # fmt: skip
    """The pre-filled sheet's text, and the leaves to decide again: (leaf, spans lost, spans).
    `gold` is the source's resolved label per leaf."""
    side = copy.source
    removed = REMOVED[side["transform"]]
    origin = f"derived from {side['derived_from']} by {side['transform']}"
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(sheets.COLUMNS)
    redecide = []
    for leaf in tree.leaves():
        pre = [copy.case.case_id, leaf.id, leaf.claim, leaf.text]
        if leaf.id in removed:
            w.writerow([*pre, "NOT_DOCUMENTED", "", "", "", "", "", origin])
            continue
        if leaf.id not in gold:
            raise PrefillError(f"{source.case_id}: no settled gold label for {leaf.id}")
        label = gold[leaf.id]
        moved = [(e, move(e.span, source, copy)) for e in label.evidence]
        lost = sum(m is None for _, m in moved)
        status = "" if lost else label.status
        if lost:
            redecide.append((leaf.id, lost, len(moved)))
        notes = " ".join(x for x in (label.notes.strip(), origin) if x)
        kept = [(e, m) for e, m in moved if m is not None]
        if not kept:
            w.writerow([*pre, status, "", "", "", "", "", notes])
        for i, (e, (doc_id, start)) in enumerate(kept):
            w.writerow([*pre, status, doc_id, e.span.quote, start, e.stance, e.support,
                        notes if i == 0 else ""])  # fmt: skip
    return buf.getvalue(), redecide


def guide(copy_id: str, redecide: Sequence[tuple[str, int, int]]) -> str:
    """The note beside a pre-filled sheet: what to do, and which leaves to decide again."""
    lines = [f"# {copy_id}: pre-filled sheet\n",
             "Pre-filled from the source case's settled gold labels, moved onto this copy. "
             "Read the chart in full and confirm or correct every row (status, spans, stance, "
             "support, notes), as for any sheet (labeling guide).\n"]  # fmt: skip
    if redecide:
        lines.append("Decide these again: their status is left blank, because a gold span "
                     "of theirs fell in text this copy removed. Their other spans are "
                     "kept.\n")  # fmt: skip
        lines += [f"- {leaf}: {lost} of {n} spans removed" for leaf, lost, n in redecide]
    return "\n".join(lines) + "\n"


def export(copy: pm.Copy, source: PARequest, gold: Mapping[str, GoldLabel], tree: CriteriaTree,
           out: Path) -> list[tuple[str, int, int]]:  # fmt: skip
    """Write <copy>.md (the chart), <copy>.csv (pre-filled) and <copy>.prefill.md (the note)."""
    text, redecide = sheet(copy, source, gold, tree)
    out.mkdir(parents=True, exist_ok=True)
    cid = copy.case.case_id
    for name, body in ((f"{cid}.md", sheets.chart_markdown(copy.case)), (f"{cid}.csv", text),
                       (f"{cid}.prefill.md", guide(cid, redecide))):  # fmt: skip
        (out / name).write_text(body, encoding="utf-8", newline="\n")
    return redecide
