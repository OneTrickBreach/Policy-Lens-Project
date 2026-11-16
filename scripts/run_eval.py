"""Run a system over dev cases and score it (C7.2). Dev only; holdout paths are refused.

    uv run python scripts/run_eval.py b0 --tree data/criteria/criteria_tree.v1.json \\
        --cases data/cases/dev/validation.jsonl --pool silver \\
        --silver data/gold/silver_dev.jsonl --red-flags-file data/criteria/red_flags.v1.json \\
        --rules policylens/baselines/rules/b0_rules.v2.json --name b0-validation-silver
    uv run python scripts/run_eval.py b1 ... --name b1-validation [--yes]
    uv run python scripts/run_eval.py pipeline ... --name v0-validation [--yes]  # GPU
    uv run python scripts/run_eval.py classical ... --classical policylens.<module>:<factory> \\
        --classical-arg <weights file> --name classical-f3-validation-silver

Another row's model loads by import path inside policylens (policylens/plugins.py): card
F3's classical system with --classical, and card F2's stage-2 scorer in the pipeline with
--scorer (in place of the pinned NLI model). Each needs its file (--classical-arg,
--scorer-arg: the weights). The model is named by that file's hash, its SHA-256 joins the
inputs, and config.json records the hook under "plugin". The classical system applies rule 5
at its recorded threshold; with none recorded it approves nothing.

--red-flags-file (Track A's red_flags.vN.json) or --red-flags names the tree's red-flag
leaves (D-021). One is required; give --red-flags no IDs only for a tree without red
flags. A tree past v0 runs only once Track A has frozen it (D-032). Each label pool has
its own flag: --gold, --silver, --adversarial. While D-033 stands, a run with gold labels
passes --unblinded <Track C's handle>, so a blind labeler's spans are used first.

B1 makes one free LLM call per case not already cached and the pipeline three. Each
unreadable or truncated answer is sent once more, and the client retries errors. More
than 20 calls needs --yes, and the group should hear about bulk runs first: the free
allowance is shared. The pipeline needs the Track C GPU and the pinned local models.
Results go to evals/results/<date>-<name>/.
"""

import argparse
import sys
from pathlib import Path

from policylens.eval import runner
from policylens.llm import models

MAX_CALLS_WITHOUT_OK = 20


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("system", choices=runner.SYSTEMS)
    p.add_argument("--tree", type=Path, required=True)
    p.add_argument("--cases", type=Path, nargs="+", required=True)
    flags = p.add_mutually_exclusive_group(required=True)
    flags.add_argument(
        "--red-flags",
        nargs="*",
        metavar="LEAF_ID",
        help="the tree's red-flag leaf IDs (none for a tree without red flags)",
    )
    flags.add_argument(
        "--red-flags-file",
        type=Path,
        help="data/criteria/red_flags.vN.json, Track A's list for the tree (PLAN.md section 7.4)",
    )
    p.add_argument("--gold", type=Path, help="gold labels (GoldLabel JSONL)")
    p.add_argument("--silver", type=Path, help="silver labels (GoldLabel JSONL)")
    p.add_argument(
        "--adversarial",
        type=Path,
        help="adversarial-pool labels, data/gold/adversarial_dev.jsonl (GoldLabel JSONL)",
    )
    p.add_argument(
        "--unblinded",
        action="append",
        default=[],
        metavar="HANDLE",
        help="an annotator who saw the generation manifests (D-033); repeatable",
    )
    p.add_argument(
        "--pool",
        action="append",
        default=[],
        choices=runner.POOLS,
        help="run only this pool's cases, keeping each label file to them; repeatable. With it, "
        "a committed partition file and label file are passed as they are",
    )
    p.add_argument("--rules", type=Path, help="B0 rules file")
    p.add_argument(
        "--classical",
        metavar="SPEC",
        help="the classical system's model, package.module:factory (card F3)",
    )
    p.add_argument(
        "--classical-arg",
        type=Path,
        metavar="FILE",
        help="the classical model's file (its weights), required with --classical",
    )
    p.add_argument(
        "--scorer",
        metavar="SPEC",
        help="the pipeline's stage-2 scorer, package.module:factory (card F2)",
    )
    p.add_argument(
        "--scorer-arg",
        type=Path,
        metavar="FILE",
        help="the scorer's file (its weights), required with --scorer",
    )
    p.add_argument(
        "--manifests",
        type=Path,
        help="injection manifests (InjectionManifest JSONL), for the silver near-miss catch rate",
    )
    p.add_argument(
        "--extraction-role",
        default=runner.b1_naive.ROLE,
        choices=sorted(r for r, m in models.ROLES.items() if models.is_free(m)),
        help="B1's extraction model (free roles only)",
    )
    p.add_argument("--name", required=True, help="the run's folder name, after the date")
    p.add_argument("--out", type=Path, default=runner.RESULTS_DIR)
    p.add_argument(
        "--yes",
        action="store_true",
        help=f"allow more than {MAX_CALLS_WITHOUT_OK} LLM calls",
    )
    args = p.parse_args(argv)  # fmt: skip
    if (args.system == "classical") != (args.classical is not None):
        p.error("--classical names the classical system's model, and only it takes one")
    if args.scorer and args.system != "pipeline":
        p.error("--scorer replaces the pipeline's stage-2 model; only the pipeline takes it")
    if bool(args.classical_arg) != bool(args.classical) or bool(args.scorer_arg) != bool(
        args.scorer
    ):
        p.error(
            "--classical and --scorer each need their file (--classical-arg, --scorer-arg), "
            "and the files go with them: the model is named by its file's hash"
        )
    pools = (("gold", args.gold), ("silver", args.silver), ("adversarial", args.adversarial))
    labels = {k: v for k, v in pools if v}
    red_flags = (
        runner.red_flags_from_file(args.red_flags_file, args.tree)
        if args.red_flags_file
        else args.red_flags
    )
    inputs = runner.Inputs(tree=args.tree, cases=args.cases, red_flags=red_flags,
                           labels=labels, b0_rules=args.rules,
                           extraction_role=args.extraction_role,
                           unblinded=args.unblinded, manifests=args.manifests,
                           pools=args.pool, classical=args.classical,
                           classical_arg=args.classical_arg, scorer=args.scorer,
                           scorer_arg=args.scorer_arg)  # fmt: skip
    per_case = runner.CALLS_PER_CASE[args.system]
    if per_case:
        _, cases, _ = runner.load(inputs)
        calls = per_case * len(cases)
        print(f"{args.system}: {len(cases)} cases, so up to {calls} extraction calls, plus "
              "one more per unreadable answer. Cached ones cost none.")  # fmt: skip
        if calls > MAX_CALLS_WITHOUT_OK and not args.yes:
            print(f"More than {MAX_CALLS_WITHOUT_OK}: tell the group, then rerun with --yes.")
            return 2
    out = runner.run(args.system, inputs, name=args.name, out_root=args.out)
    print(f"Wrote {out}")
    print((out / "metrics.json").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
