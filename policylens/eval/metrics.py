"""The PLAN.md §11.1 metrics, one function each (C5.7 skeleton, completed in C7.2).

Every proportion is a `Proportion` with its Wilson interval. Gold and silver are always
scored separately: call each function once per label pool, never on a merged one. Case
outcomes on the gold side come from `eval/derive.py` (D-007), never from a case-level label.

Implemented: the outcome metrics, evidence recall and span validity (C7.2). The others are
signatures with their definitions, completed in C9.1 once real cases and stage 2 exist.
"""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence

from policylens.eval.derive import resolve
from policylens.eval.wilson import Proportion, wilson
from policylens.schemas import (
    CriteriaTree,
    Decision,
    GoldLabel,
    InjectionManifest,
    PARequest,
    SourceSpan,
)
from policylens.schemas.results import Outcome
from policylens.verify.span import check_span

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


# ---- Span metrics ---------------------------------------------------------------------------

MIN_GOLD_COVERED = 0.5  # of the gold span's length
MIN_SPAN_ON_GOLD = 0.25  # of the system span's length: a whole-document span doesn't count


def _occurrences(text: str, quote: str) -> list[tuple[int, int]]:
    out, i = [], text.find(quote)
    while i != -1:
        out.append((i, i + len(quote)))
        i = text.find(quote, i + 1)
    return out


def _recovered(gold_span: SourceSpan, found: Sequence[SourceSpan], text: str) -> bool:
    """A system span in the same document covers at least half of the gold quote, at any
    of the places that quote occurs, and at least a quarter of that span is the gold quote."""
    places = _occurrences(text, gold_span.quote) or [(gold_span.start_char, gold_span.end_char)]
    for start, end in places:
        for s in found:
            if s.document_id != gold_span.document_id:
                continue
            overlap = min(end, s.end_char) - max(start, s.start_char)
            if overlap >= MIN_GOLD_COVERED * (end - start) and overlap >= MIN_SPAN_ON_GOLD * (
                s.end_char - s.start_char
            ):
                return True
    return False


def evidence_recall(
    decisions: Sequence[Decision], gold: Sequence[GoldLabel], cases: Sequence[PARequest]
) -> dict[str, Proportion]:
    """Per criterion (and "overall"), the share of gold evidence spans the system recovered.

    The gold spans are those labeled ENTAILED (real evidence, not a near-miss) on the resolved
    label of each (case, criterion): one per criterion however many people labeled it
    (derive.resolve). A gold span is recovered when the decision's result for the same
    criterion holds a stage-1-verified span, of either stance, in the same document, covering
    at least half the gold quote, at any occurrence of that quote, with at least a quarter of
    the system span on it. Any occurrence counts because stage 1 places an offset-less quote
    at its first one, and copy-forward text repeats sentences (docs/specs/verify-span.md).
    Whether the stance and verdict are right is support precision's job. Target >= 0.85."""
    labels = list(resolve(gold).values())
    labeled = {g.case_id for g in labels}
    by_case = _complete([d for d in decisions if d.case_id in labeled], labeled)
    texts = {d.document_id: d.text for c in cases for d in c.documents}
    found = {
        (case_id, r.criterion_id): [e.span for e in r.evidence if e.span_verified]
        for case_id, d in by_case.items()
        for r in d.criterion_results
    }
    hit, total = Counter(), Counter()
    for label in labels:
        for e in label.evidence:
            if e.support != "ENTAILED":
                continue
            if e.span.document_id not in texts:
                raise KeyError(f"gold span in {e.span.document_id}, which no case holds")
            spans = found.get((label.case_id, label.criterion_id), [])
            total[label.criterion_id] += 1
            hit[label.criterion_id] += _recovered(e.span, spans, texts[e.span.document_id])
    result = {cid: wilson(hit[cid], total[cid]) for cid in sorted(total)}
    result["overall"] = wilson(sum(hit.values()), sum(total.values()))
    return result


def span_validity(decisions: Sequence[Decision], cases: Sequence[PARequest]) -> Proportion:
    """Of every span the decisions cite, the share that stage 1 confirms again: verbatim at
    its offsets, in a document of its own case. 1.00 by construction."""
    by_id = {c.case_id: c for c in cases}
    valid = total = 0
    for d in decisions:
        if d.case_id not in by_id:
            raise KeyError(f"no case {d.case_id} to check its spans against")
        documents = by_id[d.case_id].documents
        for r in d.criterion_results:
            for e in r.evidence:
                total += 1
                valid += check_span(e.span, documents) is None
    return wilson(valid, total)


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
