"""C11.1: the stage-2 ablation (gate, advisory, off) with per-stage timing.

    uv run --no-sync python scripts/stage2_ablation.py --partition validation --name stage2-ablation
    uv run --no-sync python scripts/stage2_ablation.py --partition dev-test --name stage2-ablation

- `validation`: both reproduce suites (silver and gold validation), every model output
  replayed from `evals/suites/repro*` (no GPU, no key, no cost).
- `dev-test`: the frozen pipeline on the Track C machine, as `2026-11-23-pipeline-dev-test` ran
  it (both pools). The extraction answers come from the LLM cache that run filled, so no paid or
  new call is expected; the trace counts any that weren't cached.

Each arm is a normal logged run (`evals/results/<date>-<name>-<partition>[-<pool>]-<arm>/`),
written to a scratch folder first and moved in once every arm is done, so no run sees another's
folder as an uncommitted change. Then `<date>-<name>-<partition>/summary.json` compares the arms
per pool, says whether the gate arm reproduces the logged run, and gives the per-stage timing.
See `docs/specs/stage2-ablation.md`. Dev only (D-008).
"""

import argparse
import json
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from policylens.baselines import git_sha
from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, GOLD_DEV, RESULTS_DIR, SILVER_DEV
from policylens.eval import gate, reproduce, runner
from policylens.eval import stage2_ablation as ab

DEV_TEST_LOGGED = RESULTS_DIR / "2026-11-23-pipeline-dev-test"


def dev_test_inputs() -> runner.Inputs:
    tree = CRITERIA_DIR / "criteria_tree.v1.json"
    return runner.Inputs(
        tree=tree, cases=[CASES_DEV_DIR / "dev-test.jsonl"],
        red_flags=runner.red_flags_from_file(CRITERIA_DIR / "red_flags.v1.json", tree),
        labels={"gold": GOLD_DEV, "silver": SILVER_DEV}, unblinded=["ishan"],
        pools=("gold", "silver"),
    )  # fmt: skip


def plans(partition: str):
    """(label, inputs, base pipeline, replay source, logged run to compare the gate arm with)."""
    if partition == "validation":
        for suite in reproduce.suites():
            rec = Path(suite.recording)
            source = {"recording": reproduce._repo_rel(rec),
                      "sha256": reproduce.recording_digest(rec),
                      "note": "every model output replayed from this recording; cost_and_latency "
                              "is the replay's timing, not the models'"}  # fmt: skip
            yield (f"validation-{suite.pool}", reproduce.inputs(suite), gate.replay_pipeline(rec),
                   source, Path(suite.logged["pipeline"]))  # fmt: skip
    else:
        inputs = dev_test_inputs()
        yield "dev-test", inputs, runner.default_pipeline(inputs), None, DEV_TEST_LOGGED


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--partition", choices=("validation", "dev-test"), required=True)
    p.add_argument("--name", default="stage2-ablation")
    a = p.parse_args(argv)
    now = datetime.now(UTC)
    day = now.date().isoformat()
    summary_dir = runner.refuse_holdout(RESULTS_DIR / f"{day}-{a.name}-{a.partition}")
    if summary_dir.exists():
        print(f"{summary_dir} exists; pick another name", file=sys.stderr)
        return 1
    dirty, commit = runner._dirty(), git_sha()
    scratch = Path(tempfile.mkdtemp(prefix="stage2-ablation-"))
    report, moved = {}, []
    for label, inputs, base, source, logged in plans(a.partition):
        timer = ab.Timer()
        pipes = ab.arms(base.retriever, base.nli, client=base.client, role=base.role, timer=timer)
        pool_of = {c.case_id: c.pool for c in runner.load(inputs)[1]}
        part = {}
        for name in ab.ARMS:
            run_name = f"{a.name}-{label}-{name}"
            if (RESULTS_DIR / f"{day}-{run_name}").exists():
                raise SystemExit(f"{day}-{run_name} exists; pick another name")
            with ab.arm(name, timer):
                folder = runner.run("pipeline", inputs, name=run_name, out_root=scratch,
                                    pipeline=pipes[name], now=now, replay=source)  # fmt: skip
            metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
            decisions = ab.read_jsonl(folder / "decisions.jsonl")
            part[name] = {
                "run": folder.name,
                "outcomes": ab.outcomes(decisions, pool_of),
                "pools": {pool: ab.pool_block(b) for pool, b in metrics["pools"].items()},
                "timing": ab.timing(timer, name),
            }
            if name == "gate":
                part[name]["matches_logged_run"] = {
                    "logged": reproduce._repo_rel(logged),
                    "differences": reproduce.compare(folder, logged)[:10],
                }  # fmt: skip
            print(f"{label} {name}: {part[name]['outcomes']}", flush=True)
        trace = ab.read_jsonl(logged / "trace.jsonl")
        part["extraction_uncached_estimate"] = ab.uncached_extraction(trace, timer)
        report[label] = part
    for folder in sorted(scratch.iterdir()):
        target = RESULTS_DIR / folder.name
        if target.exists():
            raise SystemExit(f"{target} exists; the scratch runs are kept in {scratch}")
        shutil.move(str(folder), str(target))
        moved.append(target.name)
    summary_dir.mkdir(parents=True)
    config = {"task": "C11.1: the stage-2 ablation (gate, advisory, off) and per-stage timing",
              "partition": a.partition, "created_at": now.isoformat(), "git_sha": commit,
              "git_dirty": dirty, "arms": list(ab.ARMS), "off_verifier": ab.OFF_NAME,
              "runs": moved}  # fmt: skip
    for fname, data in (("config.json", config), ("summary.json", report)):
        (summary_dir / fname).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8",
                                         newline="\n")  # fmt: skip
    shutil.rmtree(scratch, ignore_errors=True)
    print(f"written to {summary_dir} (+ {len(moved)} runs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
