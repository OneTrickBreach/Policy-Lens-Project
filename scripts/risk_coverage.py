"""C10.2: the risk–coverage curve and operating point on dev (validation's silver and gold
pools), for one stage-2 verifier, or for card F3's classical system.

    uv run --no-sync python scripts/risk_coverage.py --name nli-large      # all replayed
    uv run --no-sync python scripts/risk_coverage.py --name verifier-v1 \
        --checkpoint .cache/verifier/v1/<run>                              # stage 2 on the GPU
    uv run python scripts/risk_coverage.py --name classical-f2 \
        --scorer policylens.<module>:<factory> --scorer-arg <weights>       # card F2, no GPU
    uv run python scripts/risk_coverage.py --name classical-f3 \
        --classical policylens.<module>:<factory> --classical-arg <weights> # card F3, no GPU

The pipeline runs in gate mode on each reproduce suite (`evals/suites/reproduce.json`,
`reproduce-gold.json`): retrieval and extraction replay the suite's recording, so no LLM
call is made. Stage 2 replays it too, unless `--checkpoint` names a C10.3 verifier, which
then scores the same spans on the GPU, or `--scorer` names another row's scorer (card F2's
classical row, `verify.nli.load_scorer`). Each case's would-be outcome is rules 1 to 4 on its
criterion results, before the stage-2 mode and rule 5, beside its structural confidence
(confidence-v1) and its gold-derived outcome.

With `--classical`, card F3's classical system decides each suite's cases instead
(`baselines/classical.py`), with its own confidence (classical-confidence-v1): the same rules,
curve and operating-point rule, so every scored row's threshold comes from one procedure
(card F3, "Threshold"). Its point is recorded in `decide/thresholds.py` under the name in
config.json's "verifier".

Writes evals/results/<date>-c10.2-risk-coverage-<name>/: config.json, points.jsonl and
curve.json (each pool's curve and the operating point, `decide/thresholds.py`).
Validation only: dev-test isn't scored before the row freeze (D-042).
"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from policylens import decide, repro
from policylens.baselines import classical, git_sha
from policylens.config import RESULTS_DIR
from policylens.decide import confidence, thresholds
from policylens.eval import gate, replay, reproduce, runner
from policylens.eval.derive import derive_outcomes


def classical_points(model, tree, cases, flags, gold, pool, commit) -> list:
    """Each case's would-be outcome (rules 1 to 4, no threshold) and its confidence."""
    out = []
    for case in cases:
        d = classical.decide_case(case, tree, model, red_flags=flags, commit=commit,
                                  threshold=0.0)  # fmt: skip
        would, _ = decide.outcome(tree, d.criterion_results, red_flags=flags)
        out.append(thresholds.Point(case.case_id, pool, would == "AUTO_APPROVE", d.confidence,
                                    gold[case.case_id]))  # fmt: skip
    return out


def _pipeline(recorded: Path, checkpoint: Path | None, scorer=None):
    from policylens.pipeline import Pipeline
    from policylens.retrieval.hybrid import HybridRetriever

    store = replay.Store(recorded / "models.json")
    vectors = replay.RecordedEmbeddingCache(recorded / "embeddings")
    retriever = HybridRetriever(replay.ReplayEmbedder(store), replay.ReplayReranker(store),
                                cache=vectors)  # fmt: skip
    if scorer is not None:
        nli = scorer
    elif checkpoint is None:
        nli = replay.ReplayNLI(store)
    else:
        from policylens.verify.nli import DebertaNLI

        nli = DebertaNLI(checkpoint=checkpoint)
    # Gate mode and no threshold: the would-be outcome is read off the criterion results.
    return Pipeline(retriever, nli, client=gate.replay_client(recorded), stage2="gate",
                    threshold=0.0)  # fmt: skip


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--name", required=True)
    which = p.add_mutually_exclusive_group()
    which.add_argument("--checkpoint", type=Path, help="a C10.3 verifier checkpoint directory")
    which.add_argument("--scorer", metavar="SPEC", help="card F2's classical scorer in stage 2")
    which.add_argument("--classical", metavar="SPEC", help="card F3's classical system")
    p.add_argument("--scorer-arg", type=Path, metavar="FILE", help="the scorer's weights file")
    p.add_argument("--classical-arg", type=Path, metavar="FILE", help="the model's weights file")
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = p.parse_args(argv)
    for flag, spec, arg in (("--scorer", args.scorer, args.scorer_arg),
                            ("--classical", args.classical, args.classical_arg)):  # fmt: skip
        if bool(spec) != bool(arg):
            p.error(f"{flag} and {flag}-arg go together: the model is named by its file's hash")

    now = datetime.now(UTC)
    out = runner.refuse_holdout(args.out / f"{now.date().isoformat()}-c10.2-risk-coverage-"
                                           f"{args.name}")  # fmt: skip
    if out.exists():
        print(f"{out} exists; pick another name", file=sys.stderr)
        return 1
    commit = git_sha()
    pools, points, verifier, inputs = {}, [], None, {}
    scorer = model = None
    if args.scorer:
        from policylens.verify.nli import load_scorer

        scorer = load_scorer(args.scorer, args.scorer_arg)
    if args.classical:
        model = classical.load(args.classical, args.classical_arg)
        verifier = classical.verifier_of(model)
    for suite in reproduce.suites():
        tree, cases, labels = runner.load(reproduce.inputs(suite))
        flags = runner.red_flags_from_file(suite.red_flags_file, suite.tree)
        gold = derive_outcomes(tree, labels[suite.pool], red_flags=flags)
        if model is not None:
            mine = classical_points(model, tree, cases, flags, gold, suite.pool, commit)
        else:
            pipe = _pipeline(suite.recording, args.checkpoint, scorer)
            verifier = pipe.nli.name
            mine = []
            for case in cases:
                d = pipe.decide_case(case, tree, red_flags=flags, commit=commit).decision
                would, _ = decide.outcome(tree, d.criterion_results, red_flags=flags)
                mine.append(thresholds.Point(case.case_id, suite.pool, would == "AUTO_APPROVE",
                                             d.confidence, gold[case.case_id]))  # fmt: skip
        pools[suite.pool] = mine
        points += mine
        inputs[suite.pool] = {
            "cases": runner._portable(suite.cases_file),
            "labels": runner._portable(suite.labels_file),
            "labels_sha256": runner._sha256(suite.labels_file),
            "recording": runner._portable(suite.recording),
            "recording_sha256": reproduce.recording_digest(suite.recording),
        }
    curve = {pool: thresholds.curve(ps) for pool, ps in pools.items()}
    chosen = thresholds.operating_point(pools)
    config = {
        "task": "C10.2",
        "created_at": now.isoformat(),
        "git_sha": commit,
        "git_dirty": runner._dirty(),
        "environment": repro.environment(),
        "verifier": verifier,
        "system": "pipeline" if model is None else "classical",
        "confidence": confidence.CONFIDENCE_VERSION
        if model is None
        else classical.CONFIDENCE_VERSION,
        "inputs": inputs,
        "rule": "the lowest would-be approval's confidence at which no pool has a false "
        "approval (D-055, Decision 3)",
    }
    if args.checkpoint is not None:
        from policylens.verify.nli import weights_sha256

        config["checkpoint"] = {"path": runner._portable(args.checkpoint.resolve()),
                                "weights_sha256": weights_sha256(args.checkpoint)}  # fmt: skip
    for hook, spec, arg in (("scorer", args.scorer, args.scorer_arg),
                            ("classical", args.classical, args.classical_arg)):  # fmt: skip
        if spec:
            config["plugin"] = {"hook": hook, "spec": spec, "arg": runner._portable(arg),
                                "arg_sha256": runner._sha256(arg)}  # fmt: skip
    out.mkdir(parents=True)
    for name, data in (("config.json", config),
                       ("curve.json", {"pools": curve, "operating_point": chosen})):  # fmt: skip
        (out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out / "points.jsonl").write_text(
        "".join(json.dumps(asdict(q), sort_keys=True) + "\n" for q in points),
        encoding="utf-8", newline="\n",
    )  # fmt: skip
    summary = {pool: {"cases": len(ps), "would_approve": sum(q.would_approve for q in ps),
                      "false_if_all": sum(q.would_approve and q.gold != "AUTO_APPROVE"
                                          for q in ps),
                      "gold_approvable": sum(q.gold == "AUTO_APPROVE" for q in ps)}
               for pool, ps in pools.items()}  # fmt: skip
    print(json.dumps({"verifier": verifier, "pools": summary, "operating_point": chosen}))
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
