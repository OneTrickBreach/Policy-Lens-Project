"""Smoke-test the Inkling judge (C8.3, D-041) on a few silver validation cases.

Takes the stage-1-verified spans from the pipeline's run on the 40 silver validation cases
(D-039's `...-reordered` run) and judges the first N cases that have any, in case-ID order.
Paid: one call per case and sample, at most about $0.01 each, and the run stops at
POLICYLENS_MAX_SPEND_USD (default $0.50). It reads the account before and after.

Writes evals/results/env/<date>-judge-smoke.json: tokens, cost, time, the provider that
answered, failures, and how often the judge's verdict matches DeBERTa's on the same spans.
Counts only, never chart text. A plumbing check, not a result: card F2's runs are C11.1's.

    uv run python scripts/judge_smoke.py [--cases 3] [--samples 3]
"""

import argparse
import json
import sys
import time
from collections import Counter
from datetime import date

from policylens.config import CACHE_DIR, CRITERIA_DIR, RESULTS_DIR
from policylens.eval.runner import refuse_holdout
from policylens.llm import OpenRouterClient, models
from policylens.llm.spend import key_status
from policylens.schemas import CriteriaTree, Evidence, PARequest
from policylens.verify import judge

RUN = RESULTS_DIR / "2026-11-02-pipeline-v1-validation-silver-reordered"
CASES = CACHE_DIR / "c7.3" / "validation_silver.jsonl"  # the run's input, from its config
TREE = CRITERIA_DIR / "criteria_tree.v1.json"


def read_jsonl(path):
    return [json.loads(line) for line in refuse_holdout(path).read_text("utf-8").splitlines()]


def sample_record(s: judge.Sample) -> dict:
    return {"model_served": s.model, "provider": s.provider, "cached": s.cached,
            "usage": s.usage, "failed": s.failed, "retried": s.retried,
            "problems": s.problems}  # fmt: skip


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cases", type=int, default=3)
    p.add_argument("--samples", type=int, default=judge.SAMPLES)
    args = p.parse_args(argv)

    config = json.loads(refuse_holdout(RUN / "config.json").read_text("utf-8"))
    tree = CriteriaTree.model_validate_json(refuse_holdout(TREE).read_text("utf-8"))
    cases = {c["case_id"]: PARequest.model_validate(c) for c in read_jsonl(CASES)}
    todo = []
    for d in sorted(read_jsonl(RUN / "decisions.jsonl"), key=lambda d: d["case_id"]):
        ev = [Evidence.model_validate(e) for r in d["criterion_results"] for e in r["evidence"]]
        if any(e.span_verified for e in ev):
            todo.append((cases[d["case_id"]], ev))
    todo = todo[: args.cases]

    client = OpenRouterClient()
    out = {
        "date": date.today().isoformat(),
        "model": models.JUDGE,
        "routing": models.ROUTING[models.JUDGE],
        "prompt_version": judge.PROMPT_VERSION,
        "max_tokens": judge.MAX_TOKENS,
        "reasoning": judge.REASONING,
        "samples": args.samples,
        "spans_from": RUN.name,
        "tree_sha256": config["tree_sha256"],
        "cap_usd": client.max_spend_usd,
        "account_before": key_status(),
        "cases": [],
    }
    agree = Counter()
    for case, ev in todo:
        start = time.perf_counter()
        j = judge.verify_support_judge(ev, tree, case, n=args.samples, client=client,
                                       tree_sha256=config["tree_sha256"])  # fmt: skip
        seconds = round(time.perf_counter() - start, 2)
        pairs = [] if j.failed else [
            (a.support_verdict, b.support_verdict)
            for a, b in zip(ev, j.evidence, strict=True) if a.span_verified
        ]  # fmt: skip
        agree.update(f"{a} -> {b}" for a, b in pairs)
        out["cases"].append({
            "case_id": case.case_id,
            "verified_spans": sum(e.span_verified for e in ev),
            "items": len(j.items),
            "seconds": seconds,
            "failed": j.failed,
            "verdicts": dict(Counter(b for _, b in pairs)),
            "same_as_deberta": sum(a == b for a, b in pairs),
            "samples": [sample_record(s) for s in j.samples],
        })  # fmt: skip
    out["deberta_to_judge"] = dict(sorted(agree.items()))
    out["account_after"] = key_status()
    out["spent_this_run_usd"] = client.spent
    path = RESULTS_DIR / "env" / f"{out['date']}-judge-smoke.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in out.items() if k != "cases"}, indent=2))
    for c in out["cases"]:
        tokens = [(s["usage"].get("prompt_tokens"), s["usage"].get("completion_tokens"))
                  for s in c["samples"]]  # fmt: skip
        print(c["case_id"], c["verified_spans"], c["items"], c["seconds"], c["verdicts"],
              c["same_as_deberta"], tokens, [s["failed"] for s in c["samples"]])  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
