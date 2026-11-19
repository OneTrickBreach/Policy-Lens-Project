"""Card F2's baseline trials: zero-shot NLI over 12 settings (docs/specs/f2-baseline.md).

    uv run --no-sync python scripts/f2_baseline_trials.py --name f2-baseline-trials   # GPU

C11.1's trials, brought forward to the row freeze (Track A chose it, Ishan agreed, Nov 17).
The 12 settings are Track A's: 3 hypothesis templates x 2 context widths x 2 verdict
mappings, all with the pinned `nli_large`, off the shelf.

- **Items:** C10.3's validation pairs, the items every F2 row is selected on. One per silver
  span of validation's silver-pool cases, onset-check spans left out, each (premise at width
  0, claim) once with conflicts dropped (`train.verifier_data.silver_pairs`). Width 1
  rebuilds the premise of the same items.
- **Score:** macro-F1 over the three verdicts (ENTAILED, NOT_ENTAILED, CONTRADICTED) against
  the silver support label, with `train.finetune.scores`. Verdicts are the common ground: the
  templates change which NLI label is the target, not what the verdict means.
- **Choice:** the best score, rounded to 4 places. A tie keeps support-v1 (claim, 0, argmax);
  other ties go to the earlier option in each list. Gold validation is the check, not an
  input: `scripts/validate_stage2.py --template --mapping --neighbors` runs it on the chosen
  setting afterwards.

Writes evals/results/<date>-<name>/: config.json, trials.jsonl (one line per setting) and
selection.json. Validation only (D-042); never dev-test or the holdout.
"""

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from policylens import decide, repro
from policylens.baselines import git_sha
from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, RESULTS_DIR, SILVER_DEV
from policylens.criteria import hypotheses
from policylens.data import cases as case_io
from policylens.eval import runner
from policylens.labels.agreement import read_labels
from policylens.schemas import CriteriaTree
from policylens.train import finetune
from policylens.train.verifier_data import _onset_read_by_code, nli_label, silver_pairs
from policylens.verify import support

WIDTHS = (0, 1)
SUPPORT_V1 = ("claim", 0, "argmax")
# Verdicts written in finetune.scores' label names, so every F2 row is scored by one function.
AS_LABEL = {"ENTAILED": "entailment", "NOT_ENTAILED": "neutral", "CONTRADICTED": "contradiction"}


def items(cases, labels, tree) -> list[dict]:
    """C10.3's validation items, keeping each one's span, stance and silver support. Raises if
    they aren't exactly `silver_pairs`' pairs, in order."""
    by_case = {c.case_id: c for c in cases}
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    seen: dict[tuple[str, str], set[str]] = {}
    first: dict[tuple[str, str], dict] = {}
    for g in labels:
        case = by_case.get(g.case_id)
        if case is None:
            continue
        leaf, docs = leaves[g.criterion_id], {d.document_id: d for d in case.documents}
        for e in g.evidence:
            doc = docs[e.span.document_id]
            if _onset_read_by_code(leaf, e.span, doc, case):
                continue
            key = (support.premise_for(e.span, doc), leaf.claim)
            seen.setdefault(key, set()).add(nli_label(e.stance, e.support))
            first.setdefault(key, {"case": case, "doc": doc, "leaf": leaf.id, "span": e.span,
                                   "stance": e.stance, "gold": e.support,
                                   "label": nli_label(e.stance, e.support)})  # fmt: skip
    kept = [x for k, x in first.items() if len(seen[k]) == 1]
    pairs, _ = silver_pairs(cases, labels, tree)
    mine = [(support.premise_for(x["span"], x["doc"]), leaves[x["leaf"]].claim, x["label"])
            for x in kept]  # fmt: skip
    if mine != [(p.premise, p.hypothesis, p.label) for p in pairs]:
        raise RuntimeError("the items aren't C10.3's validation pairs")
    return kept


def settings() -> list[tuple[str, int, str]]:
    return [(t, w, m) for t in hypotheses.TEMPLATES for w in WIDTHS for m in support.MAPPINGS]


def choose(trials: list[dict]) -> dict:
    """The best rounded macro-F1; a tie keeps support-v1, then the earliest setting."""
    order = {s: i for i, s in enumerate(settings())}

    def key(t):
        s = (t["template"], t["width"], t["mapping"])
        return (-round(t["macro_f1"], 4), s != SUPPORT_V1, order[s])

    return min(trials, key=key)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--name", required=True)
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = p.parse_args(argv)
    now = datetime.now(UTC)
    out = runner.refuse_holdout(args.out / f"{now.date().isoformat()}-{args.name}")
    if out.exists():
        print(f"{out} exists; pick another name", file=sys.stderr)
        return 1

    tree_path = CRITERIA_DIR / "criteria_tree.v1.json"
    tree = CriteriaTree.model_validate_json(tree_path.read_text(encoding="utf-8"))
    runner.check_frozen(tree, None, runner.FROZEN)
    cases_path = CASES_DEV_DIR / "validation.jsonl"
    cases = [c for c in case_io.read_cases(cases_path) if c.pool == "silver"]
    found = items(cases, read_labels(SILVER_DEV), tree)

    from policylens.verify.nli import DebertaNLI

    scorer, start, probs = DebertaNLI("nli_large"), time.perf_counter(), {}
    trials = []
    for template in hypotheses.TEMPLATES:
        for width in WIDTHS:
            pairs = [(support.premise_for(x["span"], x["doc"], neighbors=width),
                      tree.node(x["leaf"]).claim if template == "claim"
                      else hypotheses.hypothesis(tree, x["leaf"], x["stance"], template))
                     for x in found]  # fmt: skip
            todo = sorted(set(pairs) - probs.keys())
            probs |= dict(zip(todo, scorer.probs(todo), strict=True))
            for mapping in support.MAPPINGS:
                pred = [support.verdict(x["stance"], probs[pair], template=template,
                                        mapping=mapping)[0]
                        for x, pair in zip(found, pairs, strict=True)]  # fmt: skip
                s = finetune.scores([AS_LABEL[x["gold"]] for x in found],
                                    [AS_LABEL[v] for v in pred])  # fmt: skip
                trials.append({"template": template, "width": width, "mapping": mapping,
                               "items": len(found), "macro_f1": s["macro_f1"],
                               "accuracy": s["accuracy"], "per_verdict": s["per_label"],
                               "accepted": sum(v == "ENTAILED" for v in pred)})  # fmt: skip
    seconds = time.perf_counter() - start
    chosen = choose(trials)
    config = {
        "task": "C11.1 (card F2's baseline trials, brought forward to the row freeze)",
        "row": "F2/baseline",
        "spec": "docs/specs/f2-baseline.md",
        "created_at": now.isoformat(),
        "git_sha": git_sha(),
        "git_dirty": runner._dirty(),
        "environment": repro.environment(),
        "tree_version": tree.tree_version,
        "tree_sha256": decide.tree_sha256(tree),
        "scorer": scorer.name,
        "inputs": {
            runner._portable(f): runner._sha256(f)
            for f in (
                tree_path,
                cases_path,
                SILVER_DEV,
                hypotheses.hypotheses_path(tree.tree_version),
            )
        },  # fmt: skip
        "items": len(found),
        "margin": support.MARGIN,
        "grid": [list(s) for s in settings()],
        "score": "macro-F1 over the three verdicts on silver validation (train.finetune.scores)",
        "rule": "best macro-F1 rounded to 4; a tie keeps support-v1 (claim, 0, argmax), "
        "then the earliest setting",
        "gpu_seconds": round(seconds, 1),
    }
    selection = {"template": chosen["template"], "width": chosen["width"],
                 "mapping": chosen["mapping"], "macro_f1": chosen["macro_f1"],
                 "support_v1_macro_f1": next(t["macro_f1"] for t in trials if (
                     t["template"], t["width"], t["mapping"]) == SUPPORT_V1)}  # fmt: skip
    out.mkdir(parents=True)
    for name, data in (("config.json", config), ("selection.json", selection)):
        (out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    lines = "".join(json.dumps(t, sort_keys=True) + "\n" for t in trials)
    (out / "trials.jsonl").write_text(lines, encoding="utf-8", newline="\n")
    for t in trials:
        print(f"{t['template']:<8} w{t['width']} {t['mapping']:<6} macro-F1 {t['macro_f1']:.4f}")
    print(json.dumps(selection))
    print(f"written to {out} ({seconds:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
