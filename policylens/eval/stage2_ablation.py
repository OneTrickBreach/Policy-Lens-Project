"""C11.1: the stage-2 ablation (PLAN.md §11, "stage 2 on/off"), with per-stage timing.

Three arms of the frozen pipeline (F3/policylens), each on the same retrieval and the same
extraction answers, so stage 2 is the only thing that differs:
- **gate:** the pipeline as frozen (D-056): stage 2's verdict decides whether a quote counts;
- **advisory:** stage 2 can force an escalation and never approves a case (D-047; card F2's
  fallback, field 11, which the Nov 24 release chose);
- **off:** no support check. Every quote that passed stage 1 counts for its stance. The onset
  date check stays, since it is a rule read by code (D-043), not stage 2's judgment.

All three use the gating verifier's rule-5 operating point (`decide/thresholds.py`), so only the
stage-2 step differs. Retrieval is memoized per case within one process, and the extraction
answers come from the same cache or recording, so every arm reads the same quotes.

Nothing frozen is edited (`evals/row_freeze.json`). For the length of one arm's run, `arm()`
wraps `pipeline.verify_support` and `pipeline._stage_1`: to time them, and, for the off arm, to
accept every stage-1-verified quote. Both are restored afterwards.

**Timing (the cost and latency instrumentation):** per case and arm, the seconds spent in
retrieval, extraction (LLM calls, with how many came from the cache), stage 1 and stage 2. The
runner's own trace keeps each case's total seconds and cost. Cached extraction is not a
latency, so `summary()` estimates extraction from an uncached logged run when one is given.
"""

import contextlib
import statistics
import time
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from policylens import pipeline as pl
from policylens.decide import thresholds
from policylens.pipeline import Pipeline
from policylens.schemas import Evidence
from policylens.verify import support

ARMS = ("gate", "advisory", "off")
OFF_NAME = "stage2-off/accept-every-stage-1-quote"
STAGES = ("retrieval", "extraction", "stage1", "stage2")


class Timer:
    """Seconds per (arm, case) and stage, plus LLM call counts."""

    def __init__(self):
        self.arm: str | None = None
        self.case: str | None = None
        self.by: dict[tuple, dict[str, float]] = defaultdict(lambda: defaultdict(float))

    def add(self, key: str, value: float) -> None:
        self.by[(self.arm, self.case)][key] += value

    @contextlib.contextmanager
    def span(self, stage: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self.add(stage, time.perf_counter() - start)


class MemoRetriever:
    """The retriever, read once per (case, mode): every arm gets the same passages."""

    def __init__(self, inner, timer: Timer):
        self.inner, self.timer, self.memo = inner, timer, {}

    @property
    def name(self) -> str:
        return self.inner.name

    def retrieve(self, case, tree, mode):
        self.timer.case = case.case_id
        key = (case.case_id, mode)
        if key not in self.memo:
            with self.timer.span("retrieval"):
                self.memo[key] = self.inner.retrieve(case, tree, mode)
        return self.memo[key]

    def __getattr__(self, attr):
        return getattr(self.inner, attr)


class TimedClient:
    """The LLM client (None: the default one), timed per call."""

    def __init__(self, inner, timer: Timer):
        self.inner, self.timer = inner, timer

    def generate(self, messages, **kwargs):
        from policylens.llm import generate

        with self.timer.span("extraction"):
            r = (self.inner.generate if self.inner is not None else generate)(messages, **kwargs)
        self.timer.add("calls", 1)
        self.timer.add("cached_calls", bool(getattr(r, "cached", False)))
        return r


class OffScorer:
    """The off arm's stand-in verifier. It is never asked to judge a quote."""

    name = OFF_NAME

    def probs(self, pairs):
        return [{"entailment": 0.0, "neutral": 1.0, "contradiction": 0.0} for _ in pairs]


def _accepted(e: Evidence) -> Evidence:
    """A stage-1-verified quote counted for its stance, unless the onset check read it."""
    if not e.span_verified or e.verifier == support.ONSET_CHECK:
        return e
    return e.model_copy(update={"support_verdict": "ENTAILED", "support_score": 1.0,
                                "verifier": OFF_NAME})  # fmt: skip


def arms(retriever, nli, *, client=None, role: str | None = None, timer: Timer,
         threshold: float | None = None) -> dict[str, Pipeline]:  # fmt: skip
    """The three arms over one memoized retriever and one timed client. `threshold` is rule 5's
    point for every arm (default: the gating verifier's recorded one)."""
    point = thresholds.threshold_for(nli.name) if threshold is None else threshold
    memo, timed = MemoRetriever(retriever, timer), TimedClient(client, timer)
    extra = {} if role is None else {"role": role}
    return {
        "gate": Pipeline(memo, nli, client=timed, stage2="gate", threshold=point, **extra),
        "advisory": Pipeline(memo, nli, client=timed, stage2="advisory", threshold=point, **extra),
        "off": Pipeline(memo, OffScorer(), client=timed, stage2="gate", threshold=point, **extra),
    }


@contextlib.contextmanager
def arm(name: str, timer: Timer) -> Iterator[None]:
    """While one arm runs: stage 1 and stage 2 timed, and for `off`, every quote accepted."""
    if name not in ARMS:
        raise ValueError(f"arm must be one of {ARMS}, not {name!r}")
    real_stage1, real_stage2 = pl._stage_1, pl.verify_support

    def stage1(samples, case):
        with timer.span("stage1"):
            return real_stage1(samples, case)

    def stage2(evidence, tree, case, scorer, **kwargs):
        with timer.span("stage2"):
            out = real_stage2(evidence, tree, case, scorer, **kwargs)
        return [_accepted(e) for e in out] if name == "off" else out

    timer.arm = name
    pl._stage_1, pl.verify_support = stage1, stage2
    try:
        yield
    finally:
        pl._stage_1, pl.verify_support = real_stage1, real_stage2
        timer.arm = None


def _spread(values: Sequence[float]) -> dict:
    vals = sorted(values)
    if not vals:
        return {"median": None, "p95": None, "n": 0}
    p95 = vals[min(len(vals) - 1, round(0.95 * (len(vals) - 1)))]
    return {"median": round(statistics.median(vals), 4), "p95": round(p95, 4), "n": len(vals)}


POOL_KEYS = ("cases", "gold_outcomes", "decision_accuracy", "false_approval_rate",
             "escalation_precision", "support_precision", "refuting_citation_precision",
             "red_flag_false_holds", "near_miss_catch_rate")  # fmt: skip


def pool_block(block: Mapping) -> dict:
    """The parts of a runner pool block the ablation compares."""
    out = {k: block[k] for k in POOL_KEYS if k in block}
    if isinstance(out.get("decision_accuracy"), Mapping):
        out["decision_accuracy"] = out["decision_accuracy"].get("overall")
    return out


def outcomes(decisions: Sequence[Mapping], pool_of: Mapping[str, str]) -> dict:
    by: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for d in decisions:
        by[pool_of[d["case_id"]]][d["outcome"]] += 1
    return {p: dict(sorted(v.items())) for p, v in sorted(by.items())}


def timing(timer: Timer, arm_name: str) -> dict:
    """Per-stage seconds per case for one arm. Retrieval is timed on the first arm only."""
    rows = [v for (a, _), v in timer.by.items() if a == arm_name]
    out = {s: _spread([r.get(s, 0.0) for r in rows]) for s in STAGES}
    calls = sum(r.get("calls", 0) for r in rows)
    out["llm_calls"] = {"total": int(calls), "from_cache": int(sum(r.get("cached_calls", 0)
                                                                    for r in rows))}  # fmt: skip
    return out


def uncached_extraction(trace: Sequence[Mapping], timer: Timer, arm_name: str = "gate") -> dict:
    """Extraction's latency from an uncached logged run: each case's total seconds there, less
    this run's retrieval, stage 1 and stage 2 seconds for the same case."""
    measured = {c: sum(v.get(s, 0.0) for s in ("retrieval", "stage1", "stage2"))
                for (a, c), v in timer.by.items() if a in (arm_name, ARMS[0])}  # fmt: skip
    rows = [t for t in trace if not any(t.get("cached") or [])]
    est = [max(0.0, t["seconds"] - measured.get(t["case_id"], 0.0)) for t in rows]
    return {"cases_uncached": len(rows), "seconds": _spread(est)}


def read_jsonl(path: Path) -> list[dict]:
    import json

    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x]
