"""C9.3: run stage 2 on every gold (or silver) validation span and compare its verdict with
the person's support label. Track C machine (the NLI model runs on the GPU).

    uv run python scripts/validate_stage2.py --pool gold --unblinded ishan --name gold-round1
    uv run python scripts/validate_stage2.py --pool silver --name silver
    uv run --no-sync python scripts/validate_stage2.py --pool gold --name gold-verifier-v1 \
        --checkpoint .cache/verifier/<grid>/<run>        # C10.3's fine-tuned verifier
    uv run python scripts/validate_stage2.py --pool silver --name silver-classical-f2 \
        --scorer policylens.<module>:<factory> --scorer-arg <weights file>   # no GPU

Writes evals/results/<date>-stage2-validation-<name>/: config.json, metrics.json (the C9.3
measurement, policylens/eval/stage2.py) and spans.jsonl (one verdict per gold span). Before
the gold settle, disagreeing labels are taken by the gate's fixed rule and the run is marked
provisional. With `--checkpoint`, the scorer is that C10.3 checkpoint instead of the pinned
`nli_large`; config.json names it and its weights' SHA-256. With `--scorer`, it is another
row's scorer (card F2's classical row), loaded by import path inside policylens
(`verify.nli.load_scorer`), named by its weights file's hash (`--scorer-arg`) and checked
on every call; config.json records the import path and the file's SHA-256. That needs no
GPU.
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from policylens import decide
from policylens.baselines import git_sha
from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, GOLD_DEV, RESULTS_DIR, SILVER_DEV
from policylens.eval import runner, stage2
from policylens.eval.derive import resolve
from policylens.eval.gate import one_label_each
from policylens.schemas import CriteriaTree, GoldLabel, PARequest
from policylens.verify.support import MAPPINGS, STAGE2_VERSION, TEMPLATES

LABELS = {"gold": GOLD_DEV, "silver": SILVER_DEV}


def _rows(path: Path, model) -> list:
    text = runner.refuse_holdout(path).read_text(encoding="utf-8")
    return [model.model_validate_json(line) for line in text.splitlines() if line.strip()]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pool", choices=sorted(LABELS), required=True)
    p.add_argument("--unblinded", action="append", default=[], metavar="HANDLE")
    p.add_argument("--neighbors", type=int, default=0, help="the pipeline's context width")
    p.add_argument(
        "--template",
        default="claim",
        choices=TEMPLATES,
        help="card F2's baseline hypothesis template (support-v1: claim)",
    )
    p.add_argument(
        "--mapping",
        default="argmax",
        choices=MAPPINGS,
        help="card F2's baseline verdict mapping (support-v1: argmax)",
    )
    p.add_argument("--name", required=True)
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    which = p.add_mutually_exclusive_group()
    which.add_argument("--checkpoint", type=Path, help="a C10.3 verifier checkpoint directory")
    which.add_argument(
        "--scorer",
        metavar="SPEC",
        help="another row's scorer, package.module:factory inside policylens",
    )
    p.add_argument(
        "--scorer-arg", type=Path, metavar="FILE", help="the scorer's file (its weights)"
    )
    args = p.parse_args(argv)
    if bool(args.scorer_arg) != bool(args.scorer):
        p.error("--scorer and --scorer-arg go together: the scorer is named by its file's hash")

    tree_path = CRITERIA_DIR / "criteria_tree.v1.json"
    tree = CriteriaTree.model_validate_json(tree_path.read_text(encoding="utf-8"))
    runner.check_frozen(tree, None, runner.FROZEN)
    cases_path = CASES_DEV_DIR / "validation.jsonl"
    cases = [c for c in _rows(cases_path, PARequest) if c.pool == args.pool]
    ids = {c.case_id for c in cases}
    labels = [g for g in _rows(LABELS[args.pool], GoldLabel) if g.case_id in ids]
    try:
        chosen, provisional = list(resolve(labels, unblinded=args.unblinded).values()), False
    except ValueError:  # unsettled disagreements: before the gold settle
        chosen, provisional = one_label_each(labels, args.unblinded), True

    from policylens.verify.nli import DebertaNLI, load_scorer, weights_sha256

    if args.scorer:
        scorer = load_scorer(args.scorer, args.scorer_arg)
    else:
        scorer = DebertaNLI(checkpoint=args.checkpoint)
    now = datetime.now(UTC)
    out = runner.refuse_holdout(
        args.out / f"{now.date().isoformat()}-stage2-validation-{args.name}"
    )
    if out.exists():
        print(f"{out} exists; pick another name", file=sys.stderr)
        return 1
    rows = stage2.judged(tree, cases, chosen, scorer, neighbors=args.neighbors,
                         template=args.template, mapping=args.mapping)  # fmt: skip
    result = stage2.summarize(rows, unblinded=args.unblinded)
    config = {
        "task": "C9.3",
        "pool": args.pool,
        "created_at": now.isoformat(),
        "git_sha": git_sha(),
        "git_dirty": runner._dirty(),
        "tree_version": tree.tree_version,
        "tree_sha256": decide.tree_sha256(tree),
        "inputs": {
            runner._portable(f): runner._sha256(f)
            for f in (tree_path, cases_path, LABELS[args.pool])
        },  # fmt: skip
        "cases": len(cases),
        "unblinded": sorted(args.unblinded),
        "provisional": provisional,
        # Width, template and mapping are always recorded: STAGE2_VERSION stays support-v1
        # under every option (Track A's review, Nov 17).
        "stage2": {
            "version": STAGE2_VERSION,
            "scorer": scorer.name,
            "neighbors": args.neighbors,
            "template": args.template,
            "mapping": args.mapping,
        },
    }
    if args.checkpoint is not None:
        config["stage2"]["checkpoint"] = {
            "path": runner._portable(args.checkpoint.resolve()),
            "weights_sha256": weights_sha256(args.checkpoint),
        }
    if args.scorer is not None:
        arg = args.scorer_arg
        config["stage2"]["plugin"] = {
            "spec": args.scorer,
            "arg": runner._portable(arg) if arg else None,
            "arg_sha256": runner._sha256(arg) if arg else None,
        }
    out.mkdir(parents=True)
    for name, data in (("config.json", config), ("metrics.json", result)):
        (out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out / "spans.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows),
                                     encoding="utf-8", newline="\n")  # fmt: skip
    head = result["gating_leaves"]
    print(json.dumps({"pool": args.pool, "provisional": provisional, "spans": head["spans"],
                      "disagreement": head["disagreement"]["point"],
                      "false_acceptance": head["false_acceptance"]["point"],
                      "false_rejection": head["false_rejection"]["point"],
                      "advisory": result["rule"]["advisory"]}))  # fmt: skip
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
