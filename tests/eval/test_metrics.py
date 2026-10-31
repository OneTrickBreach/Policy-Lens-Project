"""The outcome metrics on hand-built decisions; the span metrics exist with their signatures."""

import inspect
from datetime import date

import pytest

from policylens import decide
from policylens.eval import metrics
from policylens.schemas import (
    CriterionResult,
    Document,
    Evidence,
    GoldLabel,
    LabeledSpan,
    MissingItem,
)
from tests.fixtures import pipeline as fx
from tests.schemas.factories import decision
from tests.verify.test_span import make_case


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


# ---- Span metrics, on the pipeline fixtures --------------------------------------------------


def as_decision(case, labels, drop=()):
    """What a system that cites exactly the gold spans would decide (minus `drop`)."""
    results = []
    for g in labels:
        ev = [
            Evidence(criterion_id=g.criterion_id, span=e.span, stance=e.stance,
                     span_verified=True, support_verdict="ENTAILED", support_score=1.0,
                     verifier="test")
            for e in g.evidence
            if e.span.quote not in drop
        ]  # fmt: skip
        status = (
            g.status
            if ev or g.status in ("NOT_DOCUMENTED", "NEEDS_JUDGMENT")
            else ("NOT_DOCUMENTED")
        )
        results.append(CriterionResult(criterion_id=g.criterion_id, status=status, evidence=ev))
    outcome, missing = decide.outcome(fx.TREE, results, red_flags=fx.RED_FLAGS)
    items = [MissingItem(criterion_id=c, description="records") for c in missing]
    return decision(outcome, results=results, missing=items).model_copy(
        update={"case_id": case.case_id}
    )


def fixture_run(drop=()):
    cases, gold = fx.cases(), fx.gold()
    by_case = {c.case_id: [g for g in gold if g.case_id == c.case_id] for c in cases}
    return [as_decision(c, by_case[c.case_id], drop) for c in cases], gold, cases


def test_citing_every_gold_span_recalls_all_of_them():
    decisions, gold, cases = fixture_run()
    recall = metrics.evidence_recall(decisions, gold, cases)
    # 18 gold spans: 3 + 3 + 3 + 1 + 1 + 3 + 4 across the seven cases
    assert (recall["overall"].successes, recall["overall"].n) == (18, 18)
    assert metrics.span_validity(decisions, cases).point == 1.0


def test_a_span_left_out_is_a_miss_for_its_criterion():
    decisions, gold, cases = fixture_run(drop={"Started physical therapy last week."})
    recall = metrics.evidence_recall(decisions, gold, cases)
    assert (recall[fx.CONSERVATIVE].successes, recall[fx.CONSERVATIVE].n) == (5, 6)
    assert recall[fx.RADICULAR].point == 1.0


def _one_case(text, gold_at, found_at, length):
    doc = Document.build(kind="note", owner_id="r", text=text, source="pt", case_id="r")
    case = make_case(doc, case_id="r")
    gold = GoldLabel(
        case_id="r", criterion_id=fx.CONSERVATIVE, status="MET",
        evidence=[LabeledSpan(span=doc.span(gold_at, gold_at + length), stance="SUPPORTS",
                              support="ENTAILED")],
        annotator="t", labeled_on=date(2026, 10, 28),
    )  # fmt: skip
    found = Evidence(criterion_id=fx.CONSERVATIVE, span=doc.span(*found_at), stance="SUPPORTS",
                     span_verified=True, support_verdict="ENTAILED", support_score=1.0,
                     verifier="test")  # fmt: skip
    result = CriterionResult(criterion_id=fx.CONSERVATIVE, status="MET", evidence=[found])
    d = decision("ESCALATE", results=[result]).model_copy(update={"case_id": "r"})
    return metrics.evidence_recall([d], [gold], [case])[fx.CONSERVATIVE].successes


def test_any_occurrence_of_a_repeated_quote_counts():
    # Copy-forward: the same sentence twice. Gold marked the second; stage 1 placed the first.
    s = "Six weeks of PT done. "
    text = s + "Pain persists. " + s
    second = text.rindex(s)
    assert _one_case(text, second, (0, len(s) - 1), len(s) - 1) == 1


def test_recall_needs_half_the_gold_span_covered():
    text = "Completed six weeks of supervised physical therapy without relief."
    n = len(text)  # gold: the whole sentence
    assert _one_case(text, 0, (0, int(n * 0.6)), n) == 1
    assert _one_case(text, 0, (0, int(n * 0.4)), n) == 0


def test_a_span_much_longer_than_the_gold_quote_does_not_count():
    # Review: one whole-document span per criterion used to score recall 1.0.
    text = "Seen today. " * 20 + "Six weeks of PT done. " + "Plan unchanged. " * 20
    at, length = text.index("Six weeks"), len("Six weeks of PT done.")
    assert _one_case(text, at, (0, len(text)), length) == 0  # the whole note
    assert _one_case(text, at, (at - 12, at + length), length) == 1  # the sentence, and a bit


def test_citing_the_sentence_that_holds_a_short_gold_phrase_counts():
    # Re-check: the quarter rule rejected B0's and B1's normal sentence-level citations.
    sentence = ("Exam today shows a positive straight leg raise on the right at forty degrees, "
                "with decreased sensation over the lateral foot.")  # fmt: skip
    text = "Chief complaint: back pain. " + sentence + " Plan: MRI."
    at, length = text.index("positive straight leg raise"), len("positive straight leg raise")
    whole = (text.index("Exam"), text.index("Exam") + len(sentence))
    assert _one_case(text, at, whole, length) == 1
    long_note = "Seen today. " * 30 + text + " Plan unchanged." * 30
    at = long_note.index("positive straight")
    assert _one_case(long_note, at, (0, len(long_note)), length) == 0  # still not the note


def _labels(spans_by_annotator, adjudicator=None):
    doc = Document.build(kind="note", owner_id="m", text="Six weeks of PT. No relief.",
                         source="pt", case_id="m")  # fmt: skip
    out = []
    for annotator, spans in spans_by_annotator.items():
        out.append(GoldLabel(
            case_id="m", criterion_id=fx.CONSERVATIVE, status="MET",
            evidence=[LabeledSpan(span=doc.span(s, e), stance="SUPPORTS", support=support)
                      for s, e, support in spans],
            annotator=annotator, labeled_on=date(2026, 10, 28),
            adjudicated=annotator == adjudicator, adjudicator=adjudicator if annotator ==
            adjudicator else None,
        ))  # fmt: skip
    return doc, out


def _recall_n(doc, labels, found=((0, 16),), unblinded=()):
    ev = [Evidence(criterion_id=fx.CONSERVATIVE, span=doc.span(s, e), stance="SUPPORTS",
                   span_verified=True, support_verdict="ENTAILED", support_score=1.0,
                   verifier="test") for s, e in found]  # fmt: skip
    d = decision("ESCALATE", results=[
        CriterionResult(criterion_id=fx.CONSERVATIVE, status="MET", evidence=ev)
    ]).model_copy(update={"case_id": "m"})  # fmt: skip
    r = metrics.evidence_recall([d], labels, [make_case(doc, case_id="m")],
                                unblinded=unblinded)[fx.CONSERVATIVE]  # fmt: skip
    return r.successes, r.n


def test_three_agreeing_annotators_count_each_gold_span_once():
    # Review: the triple-labeled cases counted every span three times (n = 9, not 3).
    one = [(0, 16, "ENTAILED")]
    doc, labels = _labels({"a": one, "b": one, "c": one})
    assert _recall_n(doc, labels) == (1, 1)


def test_an_adjudicated_label_replaces_the_ones_it_settled():
    doc, labels = _labels({"a": [(0, 16, "ENTAILED"), (17, 27, "ENTAILED")],
                           "z": [(0, 16, "ENTAILED")]}, adjudicator="z")  # fmt: skip
    assert _recall_n(doc, labels) == (1, 1)  # a's second span is superseded, not missed


def test_an_unblinded_annotators_spans_give_way_to_a_blind_ones():
    # D-033: "a" sorts first, but saw the manifests, so the blind "z" sets the gold spans.
    doc, labels = _labels({"a": [(0, 16, "ENTAILED"), (17, 27, "ENTAILED")],
                           "z": [(0, 16, "ENTAILED")]})  # fmt: skip
    assert _recall_n(doc, labels) == (1, 2)
    assert _recall_n(doc, labels, unblinded={"a"}) == (1, 1)


def test_a_gold_near_miss_is_not_evidence_to_recall():
    # Review: a system that rightly skipped a near-miss lost recall for it.
    doc, labels = _labels({"a": [(0, 16, "ENTAILED"), (17, 27, "NOT_ENTAILED")]})
    assert _recall_n(doc, labels) == (1, 1)


def test_a_span_from_another_case_is_invalid():
    decisions, _, cases = fixture_run()
    swapped = decisions[0].model_copy(update={"case_id": cases[1].case_id})
    p = metrics.span_validity([swapped], cases)
    assert p.successes == 0 and p.n > 0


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
