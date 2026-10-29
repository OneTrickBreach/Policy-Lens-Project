"""The PLAN.md §11.1 metrics, one function each (C5.7 skeleton, completed in C7.2).

Every proportion is a `Proportion` with its Wilson interval. Gold and silver are always
scored separately: call each function once per label pool, never on a merged one. Case
outcomes on the gold side come from `eval/derive.py` (D-007), never from a case-level label.

The three outcome-only metrics are implemented now. The span-level ones are signatures with
their definitions, because their matching rules need real cases to settle (C7.2).
"""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence

from policylens.eval.wilson import Proportion, wilson
from policylens.schemas import (
    CriteriaTree,
    Decision,
    GoldLabel,
    InjectionManifest,
    PARequest,
)
from policylens.schemas.results import Outcome

OUTCOMES: tuple[Outcome, ...] = ("AUTO_APPROVE", "ESCALATE", "INSUFFICIENT_DOCUMENTATION")


def _complete(decisions: Sequence[Decision], cases: Collection[str]) -> dict[str, Decision]:
    """One decision per expected case, or an error. A case the pipeline crashed on must not
    drop out of the denominator: that would raise the scores."""
    by_case = {}
    for d in decisions:
        if d.case_id in by_case:
            raise ValueError(f"two decisions for case {d.case_id}")
        by_case[d.case_id] = d
    expected = set(cases)
    if missing := sorted(expected - by_case.keys()):
        raise ValueError(f"no decision for {len(missing)} case(s), e.g. {missing[:3]}")
    if extra := sorted(by_case.keys() - expected):
        raise KeyError(f"decisions for case(s) outside the scored set, e.g. {extra[:3]}; "
                       "run eval/derive.py on them or drop them")  # fmt: skip
    return by_case


# ---- Outcome metrics ------------------------------------------------------------------------
# Each takes the gold-derived outcome of every case in one pool, and needs exactly one
# decision per case.


def false_approval_rate(
    decisions: Sequence[Decision], gold_outcomes: Mapping[str, Outcome]
) -> Proportion:
    """Of the cases the system auto-approved, the share whose gold-derived outcome is not
    AUTO_APPROVE. The safety metric: Wilson upper bound <= 5% on the silver holdout."""
    by_case = _complete(decisions, gold_outcomes)
    approved = [c for c, d in by_case.items() if d.outcome == "AUTO_APPROVE"]
    wrong = sum(gold_outcomes[c] != "AUTO_APPROVE" for c in approved)
    return wilson(wrong, len(approved))


def coverage(decisions: Sequence[Decision], cases: Collection[str]) -> Proportion:
    """The share of cases auto-approved: the headline metric, read at the dev-chosen
    operating point. `cases` is every case ID in the pool."""
    by_case = _complete(decisions, cases)
    return wilson(sum(d.outcome == "AUTO_APPROVE" for d in by_case.values()), len(by_case))


def decision_accuracy(
    decisions: Sequence[Decision], gold_outcomes: Mapping[str, Outcome]
) -> dict[str, Proportion]:
    """Per gold outcome class, the share of its cases the system put in the same class, plus
    "overall". Reported for B0, B1 and the full system side by side."""
    by_case = _complete(decisions, gold_outcomes)
    total, right = Counter(), Counter()
    for case_id, gold in gold_outcomes.items():
        total[gold] += 1
        right[gold] += by_case[case_id].outcome == gold
    result = {o: wilson(right[o], total[o]) for o in OUTCOMES}
    result["overall"] = wilson(sum(right.values()), sum(total.values()))
    return result


# ---- Span and routing metrics (C7.2) --------------------------------------------------------


def evidence_recall(
    decisions: Sequence[Decision], gold: Sequence[GoldLabel]
) -> dict[str, Proportion]:
    """Per criterion (and "overall"), the share of gold evidence spans the system recovered.

    Proposed matching rule: a gold span is recovered when the decision's result for the same
    criterion has a stage-1-verified span in the same document overlapping the gold quote by
    at least half its length, at any occurrence of that quote (see docs/specs/verify-span.md:
    stage 1 places an offset-less quote at its first occurrence). Target >= 0.85."""
    raise NotImplementedError("C7.2")


def span_validity(decisions: Sequence[Decision], cases: Sequence[PARequest]) -> Proportion:
    """Of every span in every result, the share whose quote is verbatim at its offsets in a
    document of its own case, re-checked with stage 1. 1.00 by construction."""
    raise NotImplementedError("C7.2")


def support_precision(decisions: Sequence[Decision], gold: Sequence[GoldLabel]) -> Proportion:
    """Of the ENTAILED verdicts from a real stage-2 verifier, the share gold confirms: a gold
    span of the same criterion and stance, labeled ENTAILED, matched as in evidence_recall.
    Baseline verdicts (verifier names starting with "baseline:") don't count. Target >= 0.95."""
    raise NotImplementedError("C7.2")


def near_miss_catch_rate(
    decisions: Sequence[Decision], manifests: Sequence[InjectionManifest]
) -> Proportion:
    """Of the planted near-miss spans that reached stage 2 (extracted and stage-1-verified),
    the share stage 2 did not mark ENTAILED. Silver only: near-misses come from manifests."""
    raise NotImplementedError("C7.2")


def refuting_citation_precision(
    decisions: Sequence[Decision], gold: Sequence[GoldLabel]
) -> Proportion:
    """Of the REFUTES spans shown to reviewers (verified and ENTAILED), the share gold
    confirms as refuting that criterion."""
    raise NotImplementedError("C7.2")


def escalation_precision(
    decisions: Sequence[Decision], gold: Sequence[GoldLabel], tree: CriteriaTree
) -> Proportion:
    """Of the escalated cases, the share where gold has an unmet, JUDGMENT-typed, or
    conflicting criterion, so a nurse really was needed. Target >= 0.70."""
    raise NotImplementedError("C7.2")


def red_flag_false_holds(
    decisions: Sequence[Decision], gold: Sequence[GoldLabel], tree: CriteriaTree
) -> Proportion:
    """Of the cases where gold marks a red-flag leaf MET, the share not auto-approved
    (D-021: a clear red flag approves at once). Reported separately."""
    raise NotImplementedError("C7.2")


def cost_and_latency(run_log: Sequence[Mapping]) -> dict[str, float]:
    """Per-case cost (from the LLM spend log) and wall-clock latency: mean, median, p95."""
    raise NotImplementedError("C7.2")
