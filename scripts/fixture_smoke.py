"""Run every system on the test fixtures and record it as an environment check (not a result).

Writes the fixtures and every run to a temporary folder, then summarizes them into
evals/results/env/<date>-pipeline-fixture-smoke.json. On a GPU it adds the v0 pipeline
(BGE-M3, bge-reranker, DeBERTa NLI) and the retrieval ablation. B1 makes up to 7 free
extraction calls and the pipeline up to 21 (its prompts differ from B1's, since its
retrieval does); all are cached after the first run. Run it from a clean, committed tree,
so the recorded commit reproduces the numbers.

    uv run python scripts/fixture_smoke.py
"""

import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from policylens.config import RESULTS_DIR
from policylens.eval import ablation, runner
from tests.fixtures import pipeline as fx


def _fraction(p: dict) -> str:
    return f"{p['successes']}/{p['n']}"


def _summary(out: Path) -> dict:
    config = json.loads((out / "config.json").read_text(encoding="utf-8"))
    gold = json.loads((out / "metrics.json").read_text(encoding="utf-8"))["pools"]["gold"]
    trace = [json.loads(t) for t in (out / "trace.jsonl").read_text(encoding="utf-8").splitlines()]
    return {
        "models": config["models"],
        "prompt_versions": config["prompt_versions"],
        "outcomes": gold["system_outcomes"],
        "decision_accuracy": _fraction(gold["decision_accuracy"]["overall"]),
        "evidence_recall": _fraction(gold["evidence_recall"]["overall"]),
        "false_approvals": _fraction(gold["false_approval_rate"]),
        "span_validity": _fraction(gold["span_validity"]),
        "decisions": {
            d["case_id"]: d["outcome"]
            for d in map(
                json.loads, (out / "decisions.jsonl").read_text(encoding="utf-8").splitlines()
            )
        },
        "trace": trace,
    }


def _ablation(out: Path) -> dict:
    m = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    return {
        "recall_at_k": {mode: _fraction(per["overall"])
                        for mode, per in m["recall_at_k"]["gold"].items()},
        "bm25_dense_agreement_mean": m["bm25_dense_agreement_mean"],
    }  # fmt: skip


def main() -> int:
    now = datetime.now(UTC)
    import torch

    gpu = torch.cuda.is_available()
    systems = ("b0", "b1", "pipeline") if gpu else ("b0", "b1")
    with tempfile.TemporaryDirectory() as tmp:
        files = fx.write(Path(tmp) / "fixtures")
        inputs = runner.Inputs(tree=files["tree"], cases=[files["cases"]],
                               red_flags=fx.RED_FLAGS, labels={"gold": files["gold"]},
                               b0_rules=files["b0_rules"])  # fmt: skip
        runs = {s: runner.run(s, inputs, name=f"{s}-fixture", out_root=Path(tmp), now=now)
                for s in systems}  # fmt: skip
        config = json.loads((runs["b1"] / "config.json").read_text(encoding="utf-8"))
        gold = json.loads((runs["b0"] / "metrics.json").read_text(encoding="utf-8"))
        record = {
            "date": now.date().isoformat(),
            "what": "B0, B1 and the v0 pipeline on the 7 hand-written fixture cases in "
            "tests/fixtures/pipeline.py, and the C8.4 retrieval ablation on them: synthetic "
            "test data written to exercise the code. NOT a result; never reported.",
            "git_sha": config["git_sha"],
            "git_dirty": config["git_dirty"],
            "red_flags": config["red_flags"],
            "gold_outcomes": gold["pools"]["gold"]["gold_outcomes"],
            **{s: _summary(runs[s]) for s in systems},
        }
        if gpu:
            retriever = runner.default_pipeline(inputs).retriever
            out = ablation.run(inputs, retriever, name="ablation-fixture", out_root=Path(tmp),
                               now=now)  # fmt: skip
            record["retrieval_ablation"] = _ablation(out)
        else:
            record["skipped"] = "pipeline and retrieval ablation: no CUDA device"
    path = RESULTS_DIR / "env" / f"{record['date']}-pipeline-fixture-smoke.json"
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    for system in systems:
        s = record[system]
        print(system, s["decision_accuracy"], "outcomes,", s["evidence_recall"], "spans,",
              s["false_approvals"], "false approvals")  # fmt: skip
    if gpu:
        print("retrieval recall@k:", record["retrieval_ablation"]["recall_at_k"])
    print(f"Wrote {path} (git {record['git_sha'][:7]}, dirty={record['git_dirty']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
