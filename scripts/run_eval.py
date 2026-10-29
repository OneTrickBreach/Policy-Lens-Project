"""Run B0 or B1 over dev cases and score them (C7.2). Dev only; holdout paths are refused.

    uv run python scripts/run_eval.py b0 --tree data/criteria/criteria_tree.v1.json \\
        --cases data/cases/dev/gold.jsonl --gold data/gold/dev.jsonl \\
        --rules data/criteria/b0_rules.v1.json --name b0-gold-dev
    uv run python scripts/run_eval.py b1 ... --name b1-gold-dev [--yes]

B1 makes one free LLM call per case not already cached. A run of more than 20 calls needs
--yes, and the group should hear about bulk runs first: the free allowance is shared.
Results go to evals/results/<date>-<name>/.
"""

import argparse
import sys
from pathlib import Path

from policylens.eval import runner

MAX_CALLS_WITHOUT_OK = 20


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("system", choices=runner.SYSTEMS)
    p.add_argument("--tree", type=Path, required=True)
    p.add_argument("--cases", type=Path, nargs="+", required=True)
    p.add_argument("--gold", type=Path, help="gold labels (GoldLabel JSONL)")
    p.add_argument("--silver", type=Path, help="silver labels (GoldLabel JSONL)")
    p.add_argument("--rules", type=Path, help="B0 rules file")
    p.add_argument("--name", required=True, help="the run's folder name, after the date")
    p.add_argument("--out", type=Path, default=runner.RESULTS_DIR)
    p.add_argument("--yes", action="store_true", help=f"allow more than {MAX_CALLS_WITHOUT_OK} "
                   "LLM calls")  # fmt: skip
    args = p.parse_args(argv)
    labels = {k: v for k, v in (("gold", args.gold), ("silver", args.silver)) if v}
    inputs = runner.Inputs(tree=args.tree, cases=args.cases, labels=labels, b0_rules=args.rules)
    if args.system == "b1":
        _, cases, _ = runner.load(inputs)
        print(f"B1: up to {len(cases)} extraction calls (cached cases cost none).")
        if len(cases) > MAX_CALLS_WITHOUT_OK and not args.yes:
            print(f"More than {MAX_CALLS_WITHOUT_OK}: tell the group, then rerun with --yes.")
            return 2
    out = runner.run(args.system, inputs, name=args.name, out_root=args.out)
    print(f"Wrote {out}")
    print((out / "metrics.json").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
