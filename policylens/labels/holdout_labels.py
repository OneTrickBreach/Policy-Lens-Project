"""Gold labels for the 40 gold holdout cases, by the evaluation steward, as read 1's first step
(B9.1; D-048, docs/specs/holdout-labels.md).

    POLICYLENS_HOLDOUT_READ=read-1 uv run python -m policylens.labels.holdout_labels export \
        --annotator <steward> --tree data/criteria/criteria_tree.v1.json
    POLICYLENS_HOLDOUT_READ=read-1 uv run python -m policylens.labels.holdout_labels seal \
        --annotator <steward> --tree data/criteria/criteria_tree.v1.json

NDA §3 lets only the evaluation steward open the holdout, by hand, at the two scheduled reads,
after the claims are pre-registered. So this tool opens it only through Track C's loader
(`eval/holdout.HoldoutRead`, read 1): the read is named twice, it is refused inside Claude
Code, the pre-registration must be merged, the working tree clean, and each file the frozen
one, and every open is logged in `evals/holdout_reads.log`.

- **export** writes each gold holdout case's chart and a blank sheet under
  `data/cases/holdout/labeling/<steward>/`: guarded and git-ignored, like the rest of the
  holdout. A sheet shows no silver label and no manifest.
- **seal** imports every sheet with the dev sheets' checks (stage 1 verbatim quotes, the
  evidence rules, every leaf once), and writes `data/gold/holdout.jsonl` only when all 40
  cases are complete. Then `policylens.data.cases hash-holdout` adds its SHA-256 to the freeze
  record, and that commit comes before any read 1 metric runs.

It calls no model: stage 1 is a string check. Labels follow rubric v1 with D-040 and D-044
(labeling guide §6). Labels come from the person (D-007, D-020): nothing here suggests one.
"""

import argparse
import json
import os
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

from policylens import config
from policylens.labels import sheets
from policylens.schemas import CriteriaTree, GoldLabel, PARequest

READ = "read-1"
GOLD_CASES = 40  # the contract's gold holdout (specification §3)
LABEL_DIR = config.CASES_HOLDOUT_DIR / "labeling"  # under the guarded, git-ignored holdout tree
WINDOW_ENDS = date(2026, 11, 10)  # one labeling window, ending with read 1 (Track A, Nov 4)
RUBRIC = ("D-040", "D-044")  # rubric v1 with these (labeling guide §6)
FREEZE_RECORD = config.DATA_DIR / "splits" / "holdout_hashes.v1.json"  # B9.3


class HoldoutLabelError(ValueError):
    pass


def _opened(read) -> list[PARequest]:
    """The gold holdout cases, opened through the read (checked against the freeze record, and
    logged)."""
    gold = [c for c in read.cases() if c.pool == "gold"]
    if len(gold) != GOLD_CASES:
        raise HoldoutLabelError(f"{len(gold)} gold holdout cases, not {GOLD_CASES}")
    return gold


def _frozen(record: Path | None = None) -> str:
    """The freeze date. Export and seal wait for B9.3 (Track C, PR #18 review), so labeling
    can't start before the freeze and the cases labeled are the frozen ones."""
    record = record or FREEZE_RECORD
    data = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
    if not data.get("frozen_on"):
        raise HoldoutLabelError("the holdout isn't frozen yet: run freeze-holdout and merge the "
                                "freeze first (B9.3)")  # fmt: skip
    return data["frozen_on"]


def _window(today: date) -> None:
    if today > WINDOW_ENDS:
        raise HoldoutLabelError(f"the labeling window ended on {WINDOW_ENDS} (D-048)")


def _rubric_merged(decisions: Path) -> None:
    if missing := [d for d in RUBRIC if not list(decisions.glob(f"{d}-*.md"))]:
        raise HoldoutLabelError(f"{missing} aren't merged: holdout gold is labeled under them")


def export(read, tree: CriteriaTree, annotator: str, out: Path = LABEL_DIR,
           today: date | None = None) -> int:  # fmt: skip
    """Each gold holdout case's chart and blank sheet, in `out/<annotator>/`. A folder that
    already holds sheets is refused, so a started labeling session is never overwritten."""
    _window(today or date.today())
    cases = _opened(read)
    d = out / annotator
    if d.exists() and any(d.glob("*.csv")):
        raise HoldoutLabelError(f"{d} already holds sheets: label those, then seal")
    d.mkdir(parents=True, exist_ok=True)
    for c in cases:
        (d / f"{c.case_id}.md").write_text(sheets.chart_markdown(c), encoding="utf-8",
                                           newline="\n")  # fmt: skip
        (d / f"{c.case_id}.csv").write_text(sheets.blank_sheet(c, tree), encoding="utf-8",
                                            newline="\n")  # fmt: skip
    return len(cases)


def seal(read, tree: CriteriaTree, annotator: str, sheet_dir: Path, labeled_on: date,
         red_flags: Sequence[str]) -> list[GoldLabel]:  # fmt: skip
    """Every sheet imported as the annotator's labels, with the dev sheets' checks. All 40 cases
    must be complete on every leaf; any problem refuses and nothing is written."""
    _window(labeled_on)
    cases = _opened(read)
    labels, problems = [], []
    for c in cases:
        path = sheet_dir / f"{c.case_id}.csv"
        if not path.exists():
            problems.append(f"{path.name}: no sheet")
            continue
        try:
            labels += sheets.import_sheet(path.read_text(encoding=sheets.SHEET_ENCODING), cases,
                                          tree, annotator, labeled_on, red_flags,
                                          split="holdout")  # fmt: skip
        except sheets.SheetError as e:
            problems += [f"{path.name}: {x}" for x in e.problems]
    leaves = {lf.id for lf in tree.leaves()}
    done: dict[str, set[str]] = {}
    for x in labels:
        done.setdefault(x.case_id, set()).add(x.criterion_id)
    if short := [c.case_id for c in cases if done.get(c.case_id, set()) != leaves]:
        problems.append(f"{len(short)} of {GOLD_CASES} cases aren't complete on every leaf")
    if problems:
        raise HoldoutLabelError("\n".join(problems))
    return labels


def write(labels: Sequence[GoldLabel], out: Path = config.GOLD_HOLDOUT) -> str:
    """The sealed labels, sorted, LF only; returns their SHA-256."""
    from policylens.labels import batches

    text = batches.sealed_text(labels)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    return batches.sha256(text)


def main(argv: Sequence[str] | None = None, environ: Mapping[str, str] = os.environ) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("export", "seal"))
    ap.add_argument("--annotator", required=True, help="the evaluation steward's handle")
    ap.add_argument("--tree", type=Path, required=True)
    ap.add_argument("--sheets", type=Path, help="default: data/cases/holdout/labeling/<you>")
    ap.add_argument("--labeled-on", type=date.fromisoformat, default=date.today())
    a = ap.parse_args(argv)
    from policylens.eval.holdout import HoldoutRead, HoldoutRefused

    tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
    try:
        flags = sheets.require_frozen(tree)
        _rubric_merged(config.REPO_ROOT / "docs" / "decisions")
        read = HoldoutRead(READ, environ=environ)  # every refusal before any holdout file
        _frozen()
        if a.cmd == "export":
            n = export(read, tree, a.annotator)
            print(f"{n} gold holdout cases exported to {LABEL_DIR / a.annotator}")
        else:
            labels = seal(read, tree, a.annotator, a.sheets or LABEL_DIR / a.annotator,
                          a.labeled_on, flags)  # fmt: skip
            digest = write(labels)
            print(f"{len(labels)} gold holdout labels sealed into "
                  f"{config.GOLD_HOLDOUT.relative_to(config.REPO_ROOT)}")  # fmt: skip
            print(f"sha256 {digest}")
            print("Next: uv run python -m policylens.data.cases hash-holdout, then commit the "
                  "labels with the hash file and the data version, before any read 1 metric "
                  "runs (docs/specs/holdout-labels.md, step 4).")  # fmt: skip
    except (HoldoutRefused, HoldoutLabelError, ValueError) as e:
        raise SystemExit(f"refused: {e}") from None


if __name__ == "__main__":
    main()
