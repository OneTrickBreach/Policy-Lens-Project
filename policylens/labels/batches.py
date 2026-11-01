"""Labeling batches: which gold dev cases each person labels, their sheets, and progress
toward 60 (B7.3; docs/specs/labels-batches.md).

    uv run python -m policylens.labels.batches plan --annotators <h1> <h2> <h3> [--unblinded <h>]
    uv run python -m policylens.labels.batches export --tree <tree.json> [--annotator <h>]
    uv run python -m policylens.labels.batches status --tree <tree.json>

Labels come from people (D-007, D-020): nothing here shows, suggests or checks a label.
"""

import argparse
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from policylens import config
from policylens.data import cases as case_io
from policylens.data import splits
from policylens.labels import sheets
from policylens.labels.agreement import human, read_labels
from policylens.schemas import CriteriaTree, GoldLabel, PARequest

PLAN = config.DATA_DIR / "splits" / "labeling_batches.v1.json"
GEN_RECORDS = config.MANIFESTS_DIR / "concept"
SHARED, SINGLE = 30, 30
ORDER = ("validation", "dev-test")  # shared from validation first, then singles continue
HANDLE = re.compile(r"^[a-z0-9-]{1,12}$")
EXPORT_DIR = config.CACHE_DIR / "labeling"


class BatchError(ValueError):
    pass


def gold_order(assignments: Sequence[splits.Assignment], records: Sequence[Mapping],
               cases: Sequence[PARequest]) -> list[tuple[str, str]]:  # fmt: skip
    """(partition, case ID) of every gold case of the ORDER partitions, by partition, then by
    the order of the slot each fills (a spare stands in its slot's place)."""
    slot_of = {r["case_id"]: r.get("replaces") or r["case_id"] for r in records}
    where = {a.case_id: a for a in assignments if a.partition in ORDER}
    gold = [c.case_id for c in cases if c.pool == "gold" and c.split == "dev"]
    missing = [c for c in gold if slot_of.get(c, c) not in where]
    if missing:
        raise BatchError(f"gold cases outside {ORDER} or unassigned: {missing[:3]}")
    slot = {c: where[slot_of.get(c, c)] for c in gold}
    ranked = sorted(gold, key=lambda c: (ORDER.index(slot[c].partition), slot[c].order))
    return [(slot[c].partition, c) for c in ranked]


def make_plan(order: Sequence[tuple[str, str]], annotators: Sequence[str],
              unblinded: Sequence[str] = ()) -> dict:  # fmt: skip
    """`order` is gold_order's. The shared 30 are validation cases only (labeling guide §7).

    An `unblinded` annotator saw validation's plan (D-033), so they get no validation single:
    the validation singles are dealt round-robin to the blind annotators, then the dev-test
    singles fill everyone up to 10, round-robin. With nobody unblinded, all three share both."""
    if len(annotators) != 3 or len(set(annotators)) != 3:
        raise BatchError("exactly 3 distinct annotator handles")
    bad = [h for h in annotators if not HANDLE.match(h)]
    if bad:
        raise BatchError(f"handles are short team handles (a-z, 0-9, -; <= 12): {bad}")
    if not set(unblinded) <= set(annotators):
        raise BatchError(f"unblinded handles must be annotators: {sorted(unblinded)}")
    if len(order) < SHARED + SINGLE:
        raise BatchError(f"{len(order)} gold dev cases; B7.3 needs {SHARED + SINGLE}")
    if any(p != "validation" for p, _ in order[:SHARED]):
        raise BatchError(f"fewer than {SHARED} validation gold cases for the shared set")
    shared = [c for _, c in order[:SHARED]]
    rest = order[SHARED : SHARED + SINGLE]
    quota = SINGLE // len(annotators)
    blind = [h for h in annotators if h not in unblinded]
    single: dict[str, list[str]] = {h: [] for h in annotators}
    val = [c for p, c in rest if p == "validation"]
    if len(val) > quota * len(blind):
        raise BatchError(f"{len(val)} validation singles don't fit {len(blind)} blind annotators")
    for i, c in enumerate(val):
        single[blind[i % len(blind)]].append(c)
    i = 0
    for c in (c for p, c in rest if p != "validation"):
        while len(single[annotators[i % len(annotators)]]) >= quota:
            i += 1
        single[annotators[i % len(annotators)]].append(c)
        i += 1
    return {
        "version": 1,
        "rule": "shared = first 30 validation gold by slot order; single = next 30 gold: "
        "validation's dealt round-robin to the blind annotators, then dev-test's filling each "
        "annotator to 10, round-robin",
        "annotators": list(annotators),
        "unblinded": list(unblinded),
        "unblinded_why": "D-033" if unblinded else None,
        "shared": shared,
        "single": single,
    }


def write_plan(plan: dict, path: Path = PLAN, replace: bool = False) -> Path:
    if path.exists() and not replace:
        raise BatchError(f"{path.name} exists and labels may point at it; pass --replace")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def assigned(plan: Mapping, handle: str) -> list[str]:
    return list(plan["shared"]) + list(plan["single"][handle])


def status(plan: Mapping, labels: Sequence[GoldLabel], tree: CriteriaTree) -> dict:
    leaves = {n.id for n in tree.leaves()}
    done: dict[tuple[str, str], set[str]] = {}
    for x in human(labels):
        done.setdefault((x.annotator, x.case_id), set()).add(x.criterion_id)

    def complete(h, c):
        return leaves <= done.get((h, c), set())

    per = {}
    for h in plan["annotators"]:
        mine = assigned(plan, h)
        per[h] = {"assigned": len(mine),
                  "started": sum((h, c) in done for c in mine),
                  "complete": sum(complete(h, c) for c in mine)}  # fmt: skip
    shared_done = [c for c in plan["shared"] if all(complete(h, c) for h in plan["annotators"])]
    single_done = [c for h, cs in plan["single"].items() for c in cs if complete(h, c)]
    return {"per_annotator": per, "shared_complete": len(shared_done),
            "single_complete": len(single_done),
            "gold_cases": len(shared_done) + len(single_done)}  # fmt: skip


def _dev_inputs():
    records, cases = [], []
    for p in ORDER:
        rp = GEN_RECORDS / f"{p}.jsonl"
        if rp.exists():
            records += [json.loads(x) for x in rp.read_text(encoding="utf-8").splitlines() if x]
        cp = case_io.dev_path(p)
        if cp.exists():
            cases += case_io.read_cases(cp)
    return records, cases


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--annotators", nargs="+", required=True)
    p.add_argument(
        "--unblinded",
        nargs="*",
        default=[],
        help="annotators who saw validation's plan (D-033): no validation singles",
    )
    p.add_argument("--replace", action="store_true")
    e = sub.add_parser("export")
    e.add_argument("--tree", type=Path, required=True)
    e.add_argument("--out", type=Path, default=EXPORT_DIR / "round1")
    e.add_argument("--annotator", help="export only this annotator's cases (each person runs "
                   "the export on their own machine)")  # fmt: skip
    s = sub.add_parser("status")
    s.add_argument("--tree", type=Path, required=True)
    s.add_argument("--labels", type=Path, default=config.GOLD_DEV)
    a = ap.parse_args()
    try:
        if a.cmd == "plan":
            records, cases = _dev_inputs()
            order = gold_order(splits.load(), records, cases)
            print(write_plan(make_plan(order, a.annotators, a.unblinded), replace=a.replace))
            return
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
        if a.cmd == "export":
            _, cases = _dev_inputs()
            by_id = {c.case_id: c for c in cases}
            if a.annotator and a.annotator not in plan["annotators"]:
                raise BatchError(f"{a.annotator} is not an annotator in the plan")
            for h in [a.annotator] if a.annotator else plan["annotators"]:
                paths = sheets.export([by_id[c] for c in assigned(plan, h)], tree, a.out / h)
                print(f"{h}: {len(paths) // 2} cases in {a.out / h}")
        else:
            labels = read_labels(a.labels) if a.labels.exists() else []
            r = status(plan, labels, tree)
            print(json.dumps(r, indent=2))
            if r["shared_complete"] == len(plan["shared"]):
                print("shared cases complete: run policylens.labels.agreement next")
    except BatchError as err:
        raise SystemExit(f"refused: {err}") from err


if __name__ == "__main__":
    main()
