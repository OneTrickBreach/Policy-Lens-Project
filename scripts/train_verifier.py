"""C10.3: fine-tune the stage-2 verifier over card F2's grid, on the fixed B9.2 silver.
Track C machine (GPU).

    uv run --no-sync python scripts/train_verifier.py --name v1

`--no-sync` keeps the GPU extra (`--extra track-c`) that a plain sync would remove.

Writes evals/results/<date>-c10.3-verifier-<name>/:
- config.json: inputs and their hashes, the base model pin, the grid, the pair counts, git
  SHA and environment;
- runs.jsonl: one line per run (config, history, best epoch, silver validation scores);
- selection.json: `finetune.select`'s table and the chosen point and median seed.

Checkpoints go to .cache/verifier/<name>/<run>/ (git-ignored). A run whose line is already
in runs.jsonl and whose checkpoint is there is skipped, so an interrupted grid resumes. Once
every run is in, only the chosen point's checkpoints are kept (`--keep-all` keeps them all).
Reads the train partition and validation's silver cases only; never dev-test (D-042) or the
holdout (D-008).
"""

import argparse
import json
import shutil
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from policylens import decide, local_models, repro
from policylens.baselines import git_sha
from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, REPO_ROOT, RESULTS_DIR, SILVER_DEV
from policylens.eval import runner
from policylens.labels.agreement import read_labels
from policylens.schemas import CriteriaTree, PARequest
from policylens.train import finetune, verifier_data
from policylens.verify.support import STAGE2_VERSION

CHECKPOINTS = REPO_ROOT / ".cache" / "verifier"


def _cases(path: Path) -> list[PARequest]:
    text = runner.refuse_holdout(path).read_text(encoding="utf-8")
    return [PARequest.model_validate_json(x) for x in text.splitlines() if x.strip()]


def _done(runs_file: Path, ckpt_root: Path) -> dict[str, dict]:
    if not runs_file.exists():
        return {}
    runs = [json.loads(x) for x in runs_file.read_text(encoding="utf-8").splitlines() if x]
    return {r["name"]: r for r in runs if (ckpt_root / r["name"] / "verifier.json").exists()}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--name", required=True, help="the grid's name, e.g. v1")
    p.add_argument("--out", type=Path, help="resume into this results folder")
    p.add_argument("--keep-all", action="store_true", help="keep every run's checkpoint")
    p.add_argument("--limit", type=int, help="only the first N runs (a smoke check)")
    args = p.parse_args(argv)

    tree_path = CRITERIA_DIR / "criteria_tree.v1.json"
    tree = CriteriaTree.model_validate_json(tree_path.read_text(encoding="utf-8"))
    runner.check_frozen(tree, None, runner.FROZEN)
    train_path, val_path = CASES_DEV_DIR / "train.jsonl", CASES_DEV_DIR / "validation.jsonl"
    train_cases = _cases(train_path)
    val_cases = [c for c in _cases(val_path) if c.pool == "silver"]
    silver = read_labels(SILVER_DEV)
    val_pairs, val_counts = verifier_data.silver_pairs(val_cases, silver, tree)

    now = datetime.now(UTC)
    out = args.out or RESULTS_DIR / f"{now.date().isoformat()}-c10.3-verifier-{args.name}"
    out = runner.refuse_holdout(out)
    ckpt_root = CHECKPOINTS / args.name
    out.mkdir(parents=True, exist_ok=True)
    runs_file = out / "runs.jsonl"
    done = _done(runs_file, ckpt_root)
    configs = finetune.grid()[: args.limit] if args.limit else finetune.grid()

    pairs_by_seed, counts_by_seed = {}, {}
    for seed in sorted({c.seed for c in configs}):
        pairs_by_seed[seed], counts = verifier_data.training_pairs(train_cases, silver, tree,
                                                                    seed=seed)  # fmt: skip
        counts_by_seed[seed] = dict(sorted(counts.items()))
    base = local_models.MODELS[finetune.BASE_ROLE]
    config = {
        "task": "C10.3",
        "name": args.name,
        "created_at": now.isoformat(),
        "git_sha": git_sha(),
        "git_dirty": runner._dirty(),
        "environment": repro.environment(),
        "tree_version": tree.tree_version,
        "tree_sha256": decide.tree_sha256(tree),
        "inputs": {
            runner._portable(f): runner._sha256(f)
            for f in (tree_path, train_path, val_path, SILVER_DEV)
        },  # fmt: skip
        "base_model": {"role": finetune.BASE_ROLE, "repo": base.repo, "revision": base.revision},
        "data": {
            "version": verifier_data.DATA_VERSION,
            "neighbors": 0,
            "hard_negative_pool": verifier_data.HARD_NEGATIVE_POOL,
            "per_leaf": 1,
            "train_cases": len(train_cases),
            "val_cases": len(val_cases),
            "train_counts_by_seed": counts_by_seed,
            "val_counts": dict(sorted(val_counts.items())),
            "val_pairs": len(val_pairs),
            "val_labels": dict(sorted(Counter(q.label for q in val_pairs).items())),
        },  # fmt: skip
        "grid": {
            "learning_rates": finetune.LEARNING_RATES,
            "class_weighting": finetune.WEIGHTING,
            "epochs": finetune.EPOCHS,
            "seeds": finetune.SEEDS,
            "runs": len(configs),
        },  # fmt: skip
        "stage2_version": STAGE2_VERSION,
        "selection": "best mean silver-validation macro-F1 over the seeds; its median seed",
    }
    if not (out / "config.json").exists():
        (out / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8",
                                         newline="\n")  # fmt: skip
    print(f"{len(configs)} runs, {len(done)} already done; {len(val_pairs)} validation pairs")
    for i, c in enumerate(configs, 1):
        if c.name in done:
            continue
        print(f"[{i}/{len(configs)}] {c.name}: {len(pairs_by_seed[c.seed])} training pairs")
        result = finetune.train(c, pairs_by_seed[c.seed], val_pairs, save_to=ckpt_root / c.name)
        with runs_file.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(result, sort_keys=True) + "\n")
        done[c.name] = result
    runs = [done[c.name] for c in configs]
    chosen = finetune.select(runs)
    chosen["checkpoint"] = runner._portable(ckpt_root / chosen["median_run"])
    (out / "selection.json").write_text(json.dumps(chosen, indent=2) + "\n", encoding="utf-8",
                                        newline="\n")  # fmt: skip
    if not args.keep_all:
        for c in configs:
            if c.point != chosen["point"] and (ckpt_root / c.name).exists():
                shutil.rmtree(ckpt_root / c.name)
    print(json.dumps({"point": chosen["point"], "median_run": chosen["median_run"],
                      "best": chosen["table"][0]}))  # fmt: skip
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
