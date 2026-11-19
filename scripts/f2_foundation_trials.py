"""Card F2's foundation trials: the Inkling Small judge over 12 prompt versions, then the
chosen version's C9.3 check on settled gold validation.

    POLICYLENS_MAX_SPEND_USD=2 uv run python scripts/f2_foundation_trials.py \\
        --name f2-foundation-trials --yes                                  # 480 paid calls
    POLICYLENS_MAX_SPEND_USD=1 uv run python scripts/f2_foundation_trials.py \\
        --name stage2-validation-gold-f2-foundation --check-gold <version> --yes   # 120 calls

C11.1's trials, brought forward to the row freeze (Ishan, Nov 17). The judge is paid
(D-041): every call passes `allow_paid`, and the process stops at POLICYLENS_MAX_SPEND_USD.

- **Versions** (`verify/judge.py`): four wordings x 0, 3 or 6 worked examples from silver-train
  (card F2, field 5). `judge-v0` is the base wording with none.
- **Items:** C10.3's validation pairs at the judge's context width (`support.F2_NEIGHBORS`,
  one sentence either side; Ishan's call, Nov 17: each F2 row runs at its own width). They
  are built by `train.verifier_data.silver_pairs`, as the deep row's are, grouped by case:
  one call per case per version, with all its items, and one sample (sample 0: the model's
  default temperature, no seed), as the card scores the trials.
- **Score:** macro-F1 over the judge's NLI labels against the pairs' labels, with
  `train.finetune.scores`, exactly the deep row's measure. An item with no readable label,
  or in a failed call, counts as NEITHER (neutral), as the judge reads it.
- **Choice:** `train.finetune.select`, the best macro-F1; ties go to fewer examples, then the
  earlier wording (base, careful, strict, brief).
- **`--check-gold <version>`:** C9.3 on settled gold validation, as `validate_stage2.py`
  measures DeBERTa, with three samples per case (the judge's score is the share of three).
  Spans the onset check reads by code (D-043) are read by code here too. A check, never an
  input to the choice.

Writes evals/results/<date>-<name>/. Validation only (D-042); never dev-test or the holdout.
"""

import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from policylens import decide, repro
from policylens.baselines import git_sha
from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, GOLD_DEV, RESULTS_DIR, SILVER_DEV
from policylens.data import cases as case_io
from policylens.eval import runner, stage2
from policylens.eval.derive import resolve
from policylens.labels.agreement import read_labels
from policylens.llm import spend
from policylens.schemas import CriteriaTree, CriterionType, Evidence
from policylens.train import finetune
from policylens.train.verifier_data import silver_pairs
from policylens.verify import judge, support
from policylens.verify.temporal import too_recent

WORDING_RANK = {w: i for i, w in enumerate(judge.WORDINGS)}
UNBLINDED = ["ishan"]  # D-033: Track C saw validation's manifests


def _versions() -> dict[str, tuple[str, int]]:
    return {judge.prompt(w, k).version: (w, k) for w in judge.WORDINGS for k in judge.SHOTS}


def _write(out: Path, files: dict) -> None:
    out.mkdir(parents=True)
    for name, data in files.items():
        if name.endswith(".jsonl"):
            text = "".join(json.dumps(r, sort_keys=True) + "\n" for r in data)
        else:
            text = json.dumps(data, indent=2) + "\n"
        (out / name).write_text(text, encoding="utf-8", newline="\n")


def _base_config(now, tree, tree_path, cases_path, labels_path) -> dict:
    return {
        "row": "F2/foundation",
        "created_at": now.isoformat(),
        "git_sha": git_sha(),
        "git_dirty": runner._dirty(),
        "environment": repro.environment(),
        "tree_version": tree.tree_version,
        "tree_sha256": decide.tree_sha256(tree),
        "inputs": {
            runner._portable(f): runner._sha256(f)
            for f in (tree_path, cases_path, labels_path, judge.EXAMPLES_PATH)
        },  # fmt: skip
        "neighbors": support.F2_NEIGHBORS,
        "model_role": "judge",
    }


def trials(tree, cases, labels=None, client=None) -> tuple[list[dict], dict]:
    """One sample per case for each of the 12 versions; one run row per version. `labels`
    defaults to the fixed B9.2 silver."""
    labels = read_labels(SILVER_DEV) if labels is None else labels
    pairs, counts = silver_pairs(cases, labels, tree,
                                 neighbors=support.F2_NEIGHBORS)  # fmt: skip
    by_case = defaultdict(list)
    for pair in pairs:
        by_case[pair.case_id].append(pair)
    case_of = {c.case_id: c for c in cases}
    tree_hash = decide.tree_sha256(tree)
    runs, served = [], set()
    for version, (wording, shots) in _versions().items():
        prompt = judge.prompt(wording, shots)
        gold, pred, failed, problems = [], [], 0, 0
        for case_id in sorted(by_case):
            mine = by_case[case_id]
            items = [judge.Item(n, p.premise, p.hypothesis) for n, p in enumerate(mine, 1)]
            sample = judge.judge_sample(case_of[case_id], items, sample_index=0,
                                        tree_sha256=tree_hash, version=prompt,
                                        client=client)  # fmt: skip
            failed += sample.failed is not None
            problems += len(sample.problems)
            if sample.model:
                served.add(sample.model)
            gold += [p.label for p in mine]
            pred += [sample.labels.get(item.n, "neutral") for item in items]
        s = finetune.scores(gold, pred)
        runs.append({"name": f"{version}-s0", "point": version, "version": version,
                     "config": {"wording": wording, "shots": shots,
                                "wording_rank": WORDING_RANK[wording], "seed": 0},
                     "val": {"macro_f1": s["macro_f1"], "accuracy": s["accuracy"],
                             "per_label": s["per_label"], "items": len(gold)},
                     "failed_calls": failed, "unreadable_items": problems})  # fmt: skip
        print(f"{version:<24} macro-F1 {s['macro_f1']:.4f}  failed {failed}  "
              f"spent ${spend.PROCESS_BUDGET.spent:.4f}", flush=True)  # fmt: skip
    meta = {
        "items": len(pairs),
        "cases": len(by_case),
        "pairs": dict(counts),
        "models_served": sorted(served),
    }
    return runs, meta


def _onset(leaves, ev: Evidence, docs, case) -> bool:
    """A span the onset check reads by code, as stage 2 reads it (D-043)."""
    return leaves[ev.criterion_id].type == CriterionType.TEMPORAL and too_recent(
        ev.span, docs[ev.span.document_id], case.requested_on)  # fmt: skip


def gold_check(tree, cases, version: str, client=None) -> list[dict]:
    """C9.3's rows for one version: every settled gold span of validation's gold cases."""
    wording, shots = _versions()[version]
    prompt = judge.prompt(wording, shots)
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    ids = {c.case_id for c in cases}
    chosen = list(resolve([g for g in read_labels(GOLD_DEV) if g.case_id in ids],
                          unblinded=UNBLINDED).values())  # fmt: skip
    by_case = defaultdict(list)
    for g in chosen:
        by_case[g.case_id].append(g)
    rows, tree_hash = [], decide.tree_sha256(tree)
    for case in cases:
        items = [(g, e) for g in by_case.get(case.case_id, []) for e in g.evidence]
        docs = {d.document_id: d for d in case.documents}
        evidence = [Evidence(criterion_id=g.criterion_id, span=e.span, stance=e.stance,
                             span_verified=True, support_verdict="UNCHECKED",
                             support_score=None, verifier=None) for g, e in items]  # fmt: skip

        by_code = {i for i, ev in enumerate(evidence) if _onset(leaves, ev, docs, case)}
        to_judge = [i for i in range(len(evidence)) if i not in by_code]
        judged = judge.verify_support_judge([evidence[i] for i in to_judge], tree, case,
                                            neighbors=support.F2_NEIGHBORS,
                                            tree_sha256=tree_hash, version=prompt,
                                            client=client)  # fmt: skip
        verdicts = dict(zip(to_judge, judged.evidence, strict=True))
        for i, (g, e) in enumerate(items):
            if i in by_code:
                (verdict, score), verifier = support.onset_verdict(e.stance), support.ONSET_CHECK
            else:
                v = verdicts[i]
                verdict, score, verifier = v.support_verdict, v.support_score, v.verifier
            rows.append({"case_id": case.case_id, "criterion_id": g.criterion_id,
                         "gates": leaves[g.criterion_id].type not in decide.ALWAYS_ESCALATE,
                         "document_id": e.span.document_id, "start_char": e.span.start_char,
                         "end_char": e.span.end_char, "stance": e.stance, "gold": e.support,
                         "verdict": verdict, "score": score, "verifier": verifier,
                         "annotator": g.annotator})  # fmt: skip
        print(f"{case.case_id}: {len(items)} spans, spent ${spend.PROCESS_BUDGET.spent:.4f}",
              flush=True)  # fmt: skip
    return rows


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--name", required=True)
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    p.add_argument(
        "--check-gold",
        metavar="VERSION",
        choices=sorted(_versions()),
        help="run the chosen version's C9.3 check on settled gold validation",
    )
    p.add_argument("--yes", action="store_true", help="allow the paid calls")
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
    pool = "gold" if args.check_gold else "silver"
    cases = [c for c in case_io.read_cases(cases_path) if c.pool == pool]
    calls = len(cases) * (judge.SAMPLES if args.check_gold else len(_versions()))
    print(f"{pool} validation: {len(cases)} cases, up to {calls} paid judge calls (plus one "
          f"per unreadable answer); cap ${spend.max_spend_from_env():.2f}")  # fmt: skip
    if not args.yes:
        print("Paid calls: rerun with --yes.")
        return 2
    start = time.perf_counter()
    labels_path = GOLD_DEV if args.check_gold else SILVER_DEV
    config = _base_config(now, tree, tree_path, cases_path, labels_path)
    if args.check_gold:
        rows = gold_check(tree, cases, args.check_gold)
        result = stage2.summarize(rows, unblinded=UNBLINDED)
        config |= {"task": "C9.3 check of card F2's foundation row (C11.1)",
                   "pool": "gold", "version": args.check_gold, "samples": judge.SAMPLES,
                   "unblinded": UNBLINDED, "cases": len(cases),
                   "spent_usd": round(spend.PROCESS_BUDGET.spent, 6),
                   "seconds": round(time.perf_counter() - start, 1)}  # fmt: skip
        _write(out, {"config.json": config, "metrics.json": result, "spans.jsonl": rows})
        head = result["gating_leaves"]
        print(json.dumps({"version": args.check_gold, "spans": head["spans"],
                          "disagreement": head["disagreement"]["point"],
                          "false_acceptance": head["false_acceptance"]["point"]}))  # fmt: skip
    else:
        runs, meta = trials(tree, cases)
        chosen = finetune.select(runs, simpler=lambda c: (c["shots"], c["wording_rank"]))
        config |= {"task": "C11.1 (card F2's foundation trials, brought forward to the freeze)",
                   "pool": "silver", "versions": list(_versions()), **meta,
                   "score": "macro-F1 over NLI labels on C10.3's validation pairs at width "
                   f"{support.F2_NEIGHBORS} (train.finetune.scores), one sample per case",
                   "rule": "train.finetune.select: best macro-F1 (4 places); ties to fewer "
                   "examples, then the earlier wording",
                   "spent_usd": round(spend.PROCESS_BUDGET.spent, 6),
                   "seconds": round(time.perf_counter() - start, 1)}  # fmt: skip
        _write(out, {"config.json": config, "runs.jsonl": runs,
                     "selection.json": {"version": chosen["point"], **chosen}})  # fmt: skip
        print(json.dumps({"chosen": chosen["point"], "spent_usd": config["spent_usd"]}))
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
