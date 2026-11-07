"""Labeling sheets: export a blind chart and sheet per case; import a filled sheet as
GoldLabels, validated in form only (B6.5; docs/specs/labels-sheets.md).

Labels come from people (D-007, D-020). Nothing here suggests or checks a judgment.
"""

import argparse
import csv
import io
import json
from collections import defaultdict
from collections.abc import Collection, Sequence
from datetime import date
from pathlib import Path

from policylens.config import CRITERIA_DIR
from policylens.schemas import (
    CriteriaTree,
    CriterionType,
    GoldLabel,
    LabeledSpan,
    PARequest,
)
from policylens.verify.span import check_label

# A filled sheet may come back from Excel as "CSV UTF-8", which starts with a byte-order mark:
# read sheets with this, and import_sheet drops a stray BOM too.
SHEET_ENCODING = "utf-8-sig"
# The claim is what a status answers; the policy clause it comes from sits beside it.
COLUMNS = ("case_id", "criterion_id", "claim", "policy_clause", "status", "document_id", "quote",
           "start_char", "stance", "support", "notes")  # fmt: skip
STATUSES = ("MET", "NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT")
STANCES = ("SUPPORTS", "REFUTES")
SUPPORTS = ("ENTAILED", "NOT_ENTAILED")  # CONTRADICTED is not used in gold v0 (guide §4)
ALWAYS_JUDGMENT = (CriterionType.JUDGMENT, CriterionType.UNRESOLVABLE)
# Leaves where rubric v1 itself prescribes NEEDS_JUDGMENT (labeling guide §6): C4 for minor
# trauma with bone health unknown, C6 for a deficit with no side, grade or course. A label
# there isn't a rubric gap, so it needs no note.
RUBRIC_JUDGMENT = ("C4.rf_trauma", "C6.rf_neurologic")


class SheetError(ValueError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


# --- export ---------------------------------------------------------------------------------


def chart_markdown(case: PARequest) -> str:
    parts = [f"# Case {case.case_id}\n\nRequested: {case.requested_on}\n"]
    for d in case.documents:
        parts.append(f"\n## {d.document_id}\n\nKind: {d.kind} · Source: {d.source}\n\n```text\n"
                     f"{d.text.rstrip(chr(10))}\n```\n")  # fmt: skip
    return "".join(parts)


def blank_sheet(case: PARequest, tree: CriteriaTree, only: Collection[str] | None = None) -> str:
    """One row per leaf, or per leaf in `only` (a relabel round's leaves)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for leaf in tree.leaves():
        if only is not None and leaf.id not in only:
            continue
        w.writerow([case.case_id, leaf.id, leaf.claim, leaf.text, "", "", "", "", "", "", ""])
    return buf.getvalue()


def export(cases: Sequence[PARequest], tree: CriteriaTree, out: Path,
           only: Collection[str] | None = None) -> list[Path]:  # fmt: skip
    if bad := [c.case_id for c in cases if c.split != "dev"]:  # refuse before touching disk
        raise SheetError([f"{cid}: holdout cases are never exported from here" for cid in bad])
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for c in cases:
        for name, text in ((f"{c.case_id}.md", chart_markdown(c)),
                           (f"{c.case_id}.csv", blank_sheet(c, tree, only))):  # fmt: skip
            p = out / name
            p.write_text(text, encoding="utf-8", newline="\n")
            paths.append(p)
    return paths


# --- import ---------------------------------------------------------------------------------


def _span(case: PARequest, document_id: str, quote: str, start: str, where: str, problems):
    try:
        doc = case.document(document_id)
    except KeyError:
        problems.append(f"{where}: no document {document_id!r} in case {case.case_id}")
        return None
    if not quote:
        problems.append(f"{where}: empty quote")
        return None
    if start.strip():
        try:
            s = int(start)
        except ValueError:
            problems.append(f"{where}: start_char {start!r} is not a number")
            return None
        if s < 0:
            problems.append(f"{where}: start_char {s} is negative")
            return None
        if doc.text[s : s + len(quote)] != quote:
            problems.append(f"{where}: the quote is not at start_char {s}")
            return None
    else:
        count = doc.text.count(quote)
        if count == 0:
            problems.append(f"{where}: quote not found verbatim in {document_id}")
            return None
        if count > 1:
            problems.append(f"{where}: quote occurs {count} times; add start_char")
            return None
        s = doc.text.index(quote)
    return doc.span(s, s + len(quote))


def rubric_prescribes_judgment(criterion_id: str, spans: list[LabeledSpan]) -> bool:
    """NEEDS_JUDGMENT the rubric itself calls for, so no "rubric is missing" note is needed: a
    contradiction (an ENTAILED quote of each stance, rubric v1 rule 5), or a RUBRIC_JUDGMENT
    leaf."""
    entailed = {e.stance for e in spans if e.support == "ENTAILED"}
    return entailed == {"SUPPORTS", "REFUTES"} or criterion_id in RUBRIC_JUDGMENT


def _status_rules(status: str, spans: list[LabeledSpan], red_flag: bool = False) -> str | None:
    """The guide's §3 evidence rules. One exception, on a red-flag leaf only (rubric v1, "A
    present item and a screen"): a screen naming other items stays REFUTES/ENTAILED beside the
    present item that makes the leaf MET."""
    entailed = {(e.stance, e.support) for e in spans if e.support == "ENTAILED"}
    sup, ref = ("SUPPORTS", "ENTAILED") in entailed, ("REFUTES", "ENTAILED") in entailed
    if status == "MET" and (not sup or (ref and not red_flag)):
        return ("MET needs a SUPPORTS/ENTAILED span and, except on a red-flag leaf, no "
                "REFUTES/ENTAILED span")  # fmt: skip
    if status == "NOT_MET" and (not ref or sup):
        return "NOT_MET needs a REFUTES/ENTAILED span and no SUPPORTS/ENTAILED span"
    if status == "NOT_DOCUMENTED" and entailed:
        return "NOT_DOCUMENTED can't have an ENTAILED span"
    return None


def import_sheet(text: str, cases: Sequence[PARequest], tree: CriteriaTree, annotator: str,
                 labeled_on: date, red_flags: Collection[str] = (),
                 only: Collection[str] | None = None,
                 split: str = "dev") -> list[GoldLabel]:  # fmt: skip
    """The sheet's labels, or SheetError listing every problem with its row number. `red_flags`
    is the tree's red-flag leaves (`red_flags_for`). With `only` (a relabel round's leaves),
    the sheet holds those leaves, each once, and no other. `split` is the cases' split: only
    the holdout-labeling tool (`labels/holdout_labels.py`, D-048) passes "holdout"."""
    if not annotator or len(annotator) > 16 or " " in annotator:
        raise SheetError([f"annotator {annotator!r}: use a short team handle, not a name"])
    by_case = {c.case_id: c for c in cases}
    leaves = {leaf.id: leaf for leaf in tree.leaves() if only is None or leaf.id in only}
    rows = list(csv.DictReader(io.StringIO(text.removeprefix("\ufeff"))))
    problems: list[str] = []
    groups: dict[tuple[str, str], list[tuple[int, dict]]] = defaultdict(list)
    for i, row in enumerate(rows, start=2):  # row 1 is the header
        groups[(row.get("case_id", "").strip(), row.get("criterion_id", "").strip())].append(
            (i, row)
        )
    labels = []
    seen_cases = set()
    for (cid, crit), group in groups.items():
        where0 = f"row {group[0][0]}"
        case = by_case.get(cid)
        if case is None:
            problems.append(f"{where0}: unknown case {cid!r}")
            continue
        if case.split != split:
            problems.append(f"{where0}: {cid} is a {case.split} case; never imported from here")
            continue
        seen_cases.add(cid)
        leaf = leaves.get(crit)
        if leaf is None:
            if only is not None and crit in {lf.id for lf in tree.leaves()}:
                problems.append(f"{where0}: {crit} isn't labeled in this round")
            else:
                problems.append(f"{where0}: {crit!r} is not a leaf of tree {tree.tree_version}")
            continue
        statuses = {r.get("status", "").strip() for _, r in group}
        if len(statuses) != 1:
            problems.append(f"{where0}: {cid}/{crit} has mixed statuses {sorted(statuses)}")
            continue
        status = statuses.pop()
        if status not in STATUSES:
            problems.append(f"{where0}: status {status!r} is not one of {STATUSES}")
            continue
        spans, notes = [], " ".join(r.get("notes", "").strip() for _, r in group).strip()
        for i, r in group:
            where = f"row {i}"
            quote, doc_id = r.get("quote", ""), r.get("document_id", "").strip()
            if not quote and not doc_id:
                continue  # a criterion row with no span
            stance, support = r.get("stance", "").strip(), r.get("support", "").strip()
            if stance not in STANCES:
                problems.append(f"{where}: stance {stance!r} is not one of {STANCES}")
                continue
            if support == "CONTRADICTED":
                problems.append(f"{where}: CONTRADICTED is not used in gold v0 (guide §4)")
                continue
            if support not in SUPPORTS:
                problems.append(f"{where}: support {support!r} is not one of {SUPPORTS}")
                continue
            span = _span(case, doc_id, quote, r.get("start_char", ""), where, problems)
            if span is not None:
                spans.append(LabeledSpan(span=span, stance=stance, support=support))
        if (rule := _status_rules(status, spans, crit in red_flags)) is not None:
            problems.append(f"{where0}: {cid}/{crit}: {rule}")
            continue
        if (status == "NEEDS_JUDGMENT" and leaf.type not in ALWAYS_JUDGMENT and not notes
                and not rubric_prescribes_judgment(crit, spans)):  # fmt: skip
            problems.append(
                f"{where0}: {cid}/{crit}: NEEDS_JUDGMENT on an automatable "
                "criterion needs a note saying what the rubric is missing"
            )
            continue
        label = GoldLabel(case_id=cid, criterion_id=crit, status=status, evidence=spans,
                          annotator=annotator, labeled_on=labeled_on, notes=notes)  # fmt: skip
        if reasons := check_label(label, case):
            problems.append(f"{where0}: {cid}/{crit}: stage 1 refused a span: {reasons}")
            continue
        labels.append(label)
    for cid in sorted(seen_cases):
        missing = sorted(set(leaves) - {crit for (c, crit) in groups if c == cid})
        if missing:
            problems.append(f"{cid}: no label for {missing}")
    if problems:
        raise SheetError(problems)
    return labels


def require_frozen(tree: CriteriaTree, criteria_dir: Path = CRITERIA_DIR) -> list[str]:
    """The tree's red flags, after Track C's runner check (D-032): a tree past v0 must have its
    version's entry in `frozen.json`, hash to it, and keep the red flags frozen with it. Raises
    otherwise. Every labeling and silver command calls this before it uses a tree."""
    from policylens.eval.runner import check_frozen  # lazily: it imports the baselines

    frozen = criteria_dir / "frozen.json"
    check_frozen(tree, None, frozen)  # the freeze first: its error says what is wrong
    flags = red_flags_for(tree, criteria_dir)
    check_frozen(tree, flags, frozen)
    return flags


def red_flags_for(tree: CriteriaTree, criteria_dir: Path = CRITERIA_DIR) -> list[str]:
    """The tree's red-flag leaves, from `red_flags.<version>.json`. A missing file, or one for
    another tree version, raises: silently having no red flags would refuse the rubric's screen
    exception on import and misderive outcomes in the audit."""
    path = criteria_dir / f"red_flags.{tree.tree_version}.json"
    if not path.exists():
        raise ValueError(f"no {path.name} for tree {tree.tree_version}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("tree_version", tree.tree_version) != tree.tree_version:
        raise ValueError(f"{path.name} is for tree {data['tree_version']}, not {tree.tree_version}")
    return list(data["red_flags"])


def merge(path: Path, labels: Sequence[GoldLabel]) -> Path:
    """Merge labels into a GoldLabel JSONL file, keyed by (case, criterion, annotator)."""

    def key(x):
        return (x["case_id"], x["criterion_id"], x["annotator"])

    existing = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line:
                obj = json.loads(line)
                existing[key(obj)] = line
    for lab in labels:
        obj = json.loads(lab.model_dump_json())
        existing[key(obj)] = lab.model_dump_json()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(existing[k] + "\n" for k in sorted(existing)), encoding="utf-8",
                    newline="\n")  # fmt: skip
    return path


def _read_cases(path: Path) -> list[PARequest]:
    return [PARequest.model_validate_json(line)
            for line in path.read_text(encoding="utf-8").splitlines() if line]  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("export", "import"):
        p = sub.add_parser(name)
        p.add_argument("--cases", type=Path, required=True)
        p.add_argument("--tree", type=Path, required=True)
    sub.choices["export"].add_argument("--out", type=Path, required=True)
    sub.choices["export"].add_argument("--case-ids", nargs="*")
    imp = sub.choices["import"]
    imp.add_argument("--sheet", type=Path, required=True)
    imp.add_argument("--annotator", required=True)
    imp.add_argument("--labeled-on", type=date.fromisoformat, required=True)
    imp.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    cases = _read_cases(a.cases)
    tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
    try:
        flags = require_frozen(tree)
    except ValueError as e:
        raise SystemExit(f"refused: {e}") from None
    if a.cmd == "export":
        if a.case_ids:
            cases = [c for c in cases if c.case_id in set(a.case_ids)]
        for p in export(cases, tree, a.out):
            print(p)
    else:
        try:
            text = a.sheet.read_text(encoding=SHEET_ENCODING)
            labels = import_sheet(text, cases, tree, a.annotator, a.labeled_on, flags)
        except SheetError as e:
            raise SystemExit("sheet refused:\n" + str(e)) from e
        print(merge(a.out, labels), f"{len(labels)} labels")


if __name__ == "__main__":
    main()
