"""Card F3's eligibility rule (field 10 (a)) on the dev-test runs: the table in D-064.

    uv run python scripts/f3_eligibility.py \
        --row B0=evals/results/<date>-b0-dev-test,evals/results/<date>-b0-adversarial ...

For each candidate, on dev-test's gold and silver pools apart:
- a present red flag on the slice sent to INSUFFICIENT_DOCUMENTATION (D-021). The slice is the
  dev-test cases with a compound-negation (`CMP-`) template planted on a red-flag leaf;
- false approvals, and escalation precision against 0.70 as a point estimate;
- acceptance criterion 5: on every scored T1 copy (conservative-care record removed, D-060)
  whose gold outcome is a records request, the outcome is one, with C2 in the missing list;
- the slice's correct routing and the coverage, for the comparison table.

It reads dev files and committed runs only, and prints counts, never case text.
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from policylens.config import REPO_ROOT
from policylens.eval.derive import derive_outcomes, resolve
from policylens.schemas import CriteriaTree, Decision, GoldLabel, InjectionManifest

TREE = REPO_ROOT / "data/criteria/criteria_tree.v1.json"
RED_FLAGS = REPO_ROOT / "data/criteria/red_flags.v1.json"
DEV_TEST = REPO_ROOT / "data/cases/dev/dev-test.jsonl"
LABELS = {
    "gold": REPO_ROOT / "data/gold/dev.jsonl",
    "silver": REPO_ROOT / "data/gold/silver_dev.jsonl",
}
MANIFESTS = REPO_ROOT / "data/manifests/dev-test.jsonl"
ADVERSARIAL = REPO_ROOT / "data/gold/adversarial_dev.jsonl"
COPIES = REPO_ROOT / "data/manifests/pt_missing_sources.jsonl"
UNBLINDED = ("ishan",)  # as the dev-test runs were scored (D-033)
T1 = "pt-missing-v1"  # removes the conservative-care record (D-060)
C2 = "C2.conservative_mgmt"


def _jsonl(path: Path, model=None) -> list:
    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    return [model.model_validate(r) for r in rows] if model else rows


def _decisions(run: Path) -> dict[str, Decision]:
    return {d.case_id: d for d in _jsonl(Path(run) / "decisions.jsonl", Decision)}


class Dev:
    """Dev-test's derived outcomes, present red flags and slice, and criterion 5's copies."""

    def __init__(self):
        self.tree = CriteriaTree.model_validate_json(TREE.read_text(encoding="utf-8"))
        self.flags = json.loads(RED_FLAGS.read_text(encoding="utf-8"))["red_flags"]
        pool_of = {c["case_id"]: c["pool"] for c in _jsonl(DEV_TEST)}
        self.ids = {p: sorted(c for c, q in pool_of.items() if q == p) for p in LABELS}
        self.outcomes, self.present = {}, {}
        for pool, path in LABELS.items():
            labels = [g for g in _jsonl(path, GoldLabel) if pool_of.get(g.case_id) == pool]
            self.outcomes[pool] = derive_outcomes(self.tree, labels, red_flags=self.flags)
            resolved = resolve(labels, unblinded=UNBLINDED)
            self.present[pool] = {c for (c, leaf), g in resolved.items()
                                  if leaf in self.flags and g.status == "MET"}  # fmt: skip

        def compound(mc) -> bool:  # a CMP- template planted on a red-flag leaf
            return mc.criterion_id in self.flags and any(
                (p.template_id or "").startswith("CMP-") for p in mc.planted
            )

        manifests = _jsonl(MANIFESTS, InjectionManifest)
        self.slice = {m.case_id for m in manifests if any(compound(mc) for mc in m.criteria)}
        transform = {r["case_id"]: r["transform"] for r in _jsonl(COPIES)}
        copies = derive_outcomes(self.tree, _jsonl(ADVERSARIAL, GoldLabel), red_flags=self.flags)
        self.criterion_5 = sorted(
            c for c, o in copies.items()
            if transform.get(c) == T1 and o == "INSUFFICIENT_DOCUMENTATION"
        )  # fmt: skip


def row(dev: Dev, dev_test_run: Path, adversarial_run: Path) -> dict:
    """One candidate's conditions (gold and silver apart) and whether it is eligible."""
    ds = _decisions(dev_test_run)
    out: dict = {}
    for pool, ids in dev.ids.items():
        gold = dev.outcomes[pool]
        approved = [c for c in ids if ds[c].outcome == "AUTO_APPROVE"]
        escalated = [c for c in ids if ds[c].outcome == "ESCALATE"]
        on_slice = [c for c in ids if c in dev.slice]
        out[pool] = {
            "red_flag_to_records_request": sum(
                c in dev.present[pool] and ds[c].outcome == "INSUFFICIENT_DOCUMENTATION"
                for c in on_slice
            ),
            "approvals": len(approved),
            "false_approvals": sum(gold[c] != "AUTO_APPROVE" for c in approved),
            "escalation_precision": [sum(gold[c] == "ESCALATE" for c in escalated), len(escalated)],
            "slice_correct": [sum(ds[c].outcome == gold[c] for c in on_slice), len(on_slice)],
            "coverage": [len(approved), len(ids)],
        }
    copies = _decisions(adversarial_run)
    passed = [c for c in dev.criterion_5 if copies[c].outcome == "INSUFFICIENT_DOCUMENTATION"
              and any(m.criterion_id == C2 for m in copies[c].missing_documentation)]  # fmt: skip
    out["criterion_5"] = [len(passed), len(dev.criterion_5)]

    def ok(p: Mapping) -> bool:
        hits, n = p["escalation_precision"]
        return (not p["red_flag_to_records_request"] and not p["false_approvals"]
                and n > 0 and hits / n >= 0.70)  # fmt: skip

    out["eligible"] = all(ok(out[p]) for p in dev.ids) and passed == dev.criterion_5
    return out


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--row", action="append", required=True,
                   help="NAME=DEV_TEST_RUN,ADVERSARIAL_RUN, in the ladder's order")  # fmt: skip
    args = p.parse_args(argv)
    dev = Dev()
    print(f"slice: {len(dev.slice)} dev-test cases; criterion 5: {len(dev.criterion_5)} T1 copies")
    for spec in args.row:
        name, runs = spec.split("=", 1)
        dev_test_run, adversarial_run = runs.split(",")
        print(name, json.dumps(row(dev, Path(dev_test_run), Path(adversarial_run))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
