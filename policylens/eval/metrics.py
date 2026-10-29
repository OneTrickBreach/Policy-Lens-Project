"""The PLAN.md §11.1 metrics, one function each (C5.7 skeleton, completed in C7.2).

Every proportion is a `Proportion` with its Wilson interval. Gold and silver are always
scored separately: call each function once per label pool, never on a merged one. Case
outcomes on the gold side come from `eval/derive.py` (D-007), never from a case-level label.

The three outcome-only metrics are implemented now. The span-level ones are signatures with
their definitions, because their matching rules need real cases to settle (C7.2).
"""

from collections import Counter
from collections.abc import Mapping, Sequence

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


def _by_case(decisions: Sequence[Decision]) -> dict[str, Decision]:
    by_case = {}
    for d in decisions:
        if d.case_id in by_case:
            raise ValueError(f"two decisions for case {d.case_id}")
        by_case[d.case_id] = d
    return by_case


def _gold_outcome(gold_outcomes: Mapping[str, Outcome], case_id: str) -> Outcome:
    try:
        return gold_outcomes[case_id]
    except KeyError:
        raise KeyError(f"no gold-derived outcome for case {case_id}; run eval/derive.py") from None


# ---- Outcome metrics ------------------------------------------------------------------------


def false_approval_rate(
    decisions: Sequence[Decision], gold_outcomes: Mapping[str, Outcome]
) -> Proportion:
    """Of the cases the system auto-approved, the share whose gold-derived outcome is not
    AUTO_APPROVE. The safety metric: Wilson upper bound <= 5% on the silver holdout."""
    approved = [d for d in _by_case(decisions).values() if d.outcome == "AUTO_APPROVE"]
    wrong = sum(_gold_outcome(gold_outcomes, d.case_id) != "AUTO_APPROVE" for d in approved)
    return wilson(wrong, len(approved))


def coverage(decisions: Sequence[Decision]) -> Proportion:
    """The share of cases auto-approved: the headline metric, read at the dev-chosen
    operating point."""
    by_case = _by_case(decisions)
    return wilson(sum(d.outcome == "AUTO_APPROVE" for d in by_case.values()), len(by_case))


def decision_accuracy(
    decisions: Sequence[Decision], gold_outcomes: Mapping[str, Outcome]
) -> dict[str, Proportion]:
    """Per gold outcome class, the share of its cases the system put in the same class, plus
    "overall". Reported for B0, B1 and the full system side by side."""
    by_case = _by_case(decisions)
    total, right = Counter(), Counter()
    for case_id, d in by_case.items():
        gold = _gold_outcome(gold_outcomes, case_id)
        total[gold] += 1
        right[gold] += d.outcome == gold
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
