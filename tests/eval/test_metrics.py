"""The outcome metrics on hand-built decisions; the span metrics exist with their signatures."""

import inspect

import pytest

from policylens.eval import metrics
from policylens.schemas import MissingItem
from tests.schemas.factories import decision


def decided(case_id: str, outcome: str):
    missing = [MissingItem(criterion_id="C2.conservative", description="PT notes")]
    d = decision(outcome, missing=missing if outcome == "INSUFFICIENT_DOCUMENTATION" else None)
    return d.model_copy(update={"case_id": case_id})


# 6 cases: the system approves 3, one of them wrongly.
SYSTEM = {
    "c1": "AUTO_APPROVE",
    "c2": "AUTO_APPROVE",
    "c3": "AUTO_APPROVE",
    "c4": "ESCALATE",
    "c5": "ESCALATE",
    "c6": "INSUFFICIENT_DOCUMENTATION",
}
GOLD = {
    "c1": "AUTO_APPROVE",
    "c2": "AUTO_APPROVE",
    "c3": "ESCALATE",  # the false approval
    "c4": "ESCALATE",
    "c5": "INSUFFICIENT_DOCUMENTATION",
    "c6": "INSUFFICIENT_DOCUMENTATION",
}
DECISIONS = [decided(c, o) for c, o in SYSTEM.items()]


def test_false_approval_rate_counts_only_approved_cases():
    p = metrics.false_approval_rate(DECISIONS, GOLD)
    assert (p.successes, p.n) == (1, 3)


def test_coverage_is_the_share_auto_approved():
    p = metrics.coverage(DECISIONS, GOLD)
    assert (p.successes, p.n, p.point) == (3, 6, 0.5)


def test_decision_accuracy_is_per_gold_class_and_overall():
    acc = metrics.decision_accuracy(DECISIONS, GOLD)
    counts = {k: (p.successes, p.n) for k, p in acc.items()}
    assert counts == {
        "AUTO_APPROVE": (2, 2),
        "ESCALATE": (1, 2),
        "INSUFFICIENT_DOCUMENTATION": (1, 2),
        "overall": (4, 6),
    }


def test_no_approvals_gives_an_uninformative_false_approval_rate():
    p = metrics.false_approval_rate([decided("c4", "ESCALATE")], {"c4": "ESCALATE"})
    assert p.n == 0 and p.point is None


def test_a_case_without_a_gold_outcome_is_an_error_not_a_skip():
    with pytest.raises(KeyError, match="derive"):
        metrics.false_approval_rate([*DECISIONS, decided("c9", "AUTO_APPROVE")], GOLD)


def test_two_decisions_for_one_case_are_an_error():
    with pytest.raises(ValueError, match="two decisions"):
        metrics.coverage([*DECISIONS, decided("c1", "ESCALATE")], GOLD)


@pytest.mark.parametrize(
    "metric",
    [
        metrics.false_approval_rate,
        metrics.coverage,
        metrics.decision_accuracy,
    ],
)
def test_a_missing_decision_is_an_error_not_a_better_score(metric):
    # Review: with 6 cases and 1 decision, coverage and accuracy used to report 1/1.
    with pytest.raises(ValueError, match="no decision for 5 case"):
        metric([decided("c1", "AUTO_APPROVE")], GOLD)


SECTION_11_1 = [
    "false_approval_rate",
    "coverage",
    "evidence_recall",
    "span_validity",
    "support_precision",
    "near_miss_catch_rate",
    "refuting_citation_precision",
    "escalation_precision",
    "decision_accuracy",
    "red_flag_false_holds",
    "cost_and_latency",
]  # inter-annotator agreement lives in labels/agreement.py (Track B)


def test_every_section_11_1_metric_has_a_documented_function():
    for name in SECTION_11_1:
        fn = getattr(metrics, name)
        assert inspect.getdoc(fn), name
        assert "return" in inspect.get_annotations(fn), name
