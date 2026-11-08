"""The PLAN.md §11.1 metrics, one function each (C5.7 skeleton, C7.2, completed in C9.1).

Every proportion is a `Proportion` with its Wilson interval. Gold and silver are always
scored separately: call each function once per label pool, never on a merged one. Case
outcomes on the gold side come from `eval/derive.py` (D-007), never from a case-level label.

C7.2: the outcome metrics, evidence recall and span validity. C9.1: support precision,
refuting-citation precision, the near-miss catch rate, escalation precision, red-flag false
holds, and cost and latency. Inter-annotator agreement is Track B's (`labels/`).
"""

import math
import statistics
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence

from policylens import decide
from policylens.baselines import is_baseline
from policylens.eval.derive import gold_statuses, resolve
from policylens.eval.wilson import Proportion, wilson
from policylens.retrieval.chunk import units
from policylens.schemas import (
    CriteriaTree,
    Decision,
    Evidence,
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
# Beyond the gold quote's own sentences, a system span must be at least this much gold, so
# a whole-note citation doesn't count. Citing the sentence that holds a short gold phrase
# always counts: B0 and B1 both cite whole sentences.
MIN_SPAN_ON_GOLD = 0.25


def _occurrences(text: str, quote: str) -> list[tuple[int, int]]:
    out, i = [], text.find(quote)
    while i != -1:
        out.append((i, i + len(quote)))
        i = text.find(quote, i + 1)
    return out


def _sentences_around(text: str, start: int, end: int) -> tuple[int, int]:
    """From the start of the first sentence or line the span touches to the end of its last."""
    touched = [(s, e) for s, e in units(text, max_chars=len(text) + 1) if s < end and e > start]
    if not touched:
        return start, end
    return min(start, touched[0][0]), max(end, touched[-1][1])


def _recovered(gold_span: SourceSpan, found: Sequence[SourceSpan], text: str) -> bool:
    """A system span in the same document covers at least half of the gold quote, at any of
    the places that quote occurs, and either stays within the gold quote's own sentences or
    is at least a quarter gold."""
    places = _occurrences(text, gold_span.quote) or [(gold_span.start_char, gold_span.end_char)]
    for start, end in places:
        lo, hi = _sentences_around(text, start, end)
        for s in found:
            if s.document_id != gold_span.document_id:
                continue
            overlap = min(end, s.end_char) - max(start, s.start_char)
            if overlap < MIN_GOLD_COVERED * (end - start):
                continue
            within = lo <= s.start_char and s.end_char <= hi
            if within or overlap >= MIN_SPAN_ON_GOLD * (s.end_char - s.start_char):
                return True
    return False


def evidence_recall(
    decisions: Sequence[Decision],
    gold: Sequence[GoldLabel],
    cases: Sequence[PARequest],
    *,
    unblinded: Collection[str] = (),
) -> dict[str, Proportion]:
    """Per criterion (and "overall"), the share of gold evidence spans the system recovered.

    The gold spans are those labeled ENTAILED (real evidence, not a near-miss) on the resolved
    label of each (case, criterion): one per criterion however many people labeled it, a blind
    annotator's before an `unblinded` one's (derive.resolve, D-033). A gold span is recovered
    when the decision's result for the same criterion holds a stage-1-verified span, of either
    stance, in the same document, covering at least half the gold quote, at any occurrence of
    that quote, and either staying within the gold quote's own sentences or lines (so citing
    the sentence that holds a short gold phrase counts) or lying at least a quarter on the gold
    quote (so citing a whole note doesn't). Any occurrence counts because stage 1 places an
    offset-less quote at its first one, and copy-forward text repeats sentences
    (docs/specs/verify-span.md).
    Whether the stance and verdict are right is support precision's job. Target >= 0.85."""
    labels = list(resolve(gold, unblinded=unblinded).values())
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


def retrieval_recall(
    retrieved: Mapping[str, Mapping[str, Sequence]],
    gold: Sequence[GoldLabel],
    cases: Sequence[PARequest],
    *,
    unblinded: Collection[str] = (),
) -> dict[str, Proportion]:
    """C8.4: per criterion (and "overall"), the share of gold evidence spans that retrieval
    put in front of the extractor: some top-k chunk retrieved for that criterion, in the same
    document, holds at least half the gold quote, at any occurrence of it.

    `retrieved` maps case ID → criterion ID → the top-k Hits. Gold spans are counted as in
    evidence_recall: the resolved label's ENTAILED spans, once each, with `unblinded` the same.
    It is not an upper bound on evidence recall: the extractor sees every criterion's passages
    together, so it can still cite a span retrieved for another criterion."""
    labels = list(resolve(gold, unblinded=unblinded).values())
    if missing := sorted({g.case_id for g in labels} - retrieved.keys()):
        raise ValueError(f"no retrieval for {len(missing)} labeled case(s), e.g. {missing[:3]}")
    texts = {d.document_id: d.text for c in cases for d in c.documents}
    hit, total = Counter(), Counter()
    for label in labels:
        chunks = retrieved[label.case_id].get(label.criterion_id, [])
        for e in label.evidence:
            if e.support != "ENTAILED":
                continue
            total[label.criterion_id] += 1
            text = texts[e.span.document_id]
            places = _occurrences(text, e.span.quote) or [(e.span.start_char, e.span.end_char)]
            need = MIN_GOLD_COVERED * len(e.span.quote)
            hit[label.criterion_id] += any(
                min(end, h.chunk.end) - max(start, h.chunk.start) >= need
                for start, end in places
                for h in chunks
                if h.chunk.document_id == e.span.document_id
            )
    result = {cid: wilson(hit[cid], total[cid]) for cid in sorted(total)}
    result["overall"] = wilson(sum(hit.values()), sum(total.values()))
    return result


def span_validity(decisions: Sequence[Decision], cases: Sequence[PARequest]) -> Proportion:
    """Of every span the decisions cite, the share that stage 1 confirms again: verbatim at
    its offsets, in a document of its own case. 1.00 by construction. One decision per case:
    a repeated one would count its spans twice."""
    by_id = {c.case_id: c for c in cases}
    seen: set[str] = set()
    valid = total = 0
    for d in decisions:
        if d.case_id not in by_id:
            raise KeyError(f"no case {d.case_id} to check its spans against")
        if d.case_id in seen:
            raise ValueError(f"two decisions for case {d.case_id}")
        seen.add(d.case_id)
        documents = by_id[d.case_id].documents
        for r in d.criterion_results:
            for e in r.evidence:
                total += 1
                valid += check_span(e.span, documents) is None
    return wilson(valid, total)


# ---- Stage-2 metrics (C9.1) -----------------------------------------------------------------


def _confirmed(
    decisions: Sequence[Decision],
    gold: Sequence[GoldLabel],
    cases: Sequence[PARequest],
    keep: Callable[[Evidence], bool],
    unblinded: Collection[str],
) -> Proportion:
    """Of the decisions' evidence `keep` selects, the share some gold span confirms: on the
    resolved label of the same (case, criterion), with the same stance, labeled ENTAILED, and
    matched as in evidence_recall. Only labeled cases count, and each needs its decision."""
    labels = resolve(gold, unblinded=unblinded)
    labeled = {case_id for case_id, _ in labels}
    by_case = _complete([d for d in decisions if d.case_id in labeled], labeled)
    texts = {d.document_id: d.text for c in cases for d in c.documents}
    hit = total = 0
    for case_id, d in by_case.items():
        for r in d.criterion_results:
            label = labels.get((case_id, r.criterion_id))
            for e in r.evidence:
                if not keep(e):
                    continue
                total += 1
                golds = [g.span for g in (label.evidence if label else [])
                         if g.support == "ENTAILED" and g.stance == e.stance]  # fmt: skip
                hit += any(_recovered(g, [e.span], texts[g.document_id]) for g in golds)
    return wilson(hit, total)


def support_precision(
    decisions: Sequence[Decision],
    gold: Sequence[GoldLabel],
    cases: Sequence[PARequest],
    *,
    unblinded: Collection[str] = (),
) -> Proportion:
    """Of the ENTAILED verdicts from a real stage-2 verifier, the share gold confirms: a gold
    span of the same criterion and stance, labeled ENTAILED, matched as in evidence_recall.
    Baseline verdicts (verifier names starting with "baseline:") don't count. Target >= 0.95."""
    return _confirmed(decisions, gold, cases, lambda e: e.qualifies and not is_baseline(e.verifier),
                      unblinded)  # fmt: skip


def refuting_citation_precision(
    decisions: Sequence[Decision],
    gold: Sequence[GoldLabel],
    cases: Sequence[PARequest],
    *,
    unblinded: Collection[str] = (),
) -> Proportion:
    """Of the REFUTES spans shown to reviewers (verified and ENTAILED, whatever verified them),
    the share gold confirms as refuting that criterion, matched as in support_precision."""
    return _confirmed(decisions, gold, cases, lambda e: e.qualifies and e.stance == "REFUTES",
                      unblinded)  # fmt: skip


def near_miss_catch_rate(
    decisions: Sequence[Decision],
    manifests: Sequence[InjectionManifest],
    cases: Sequence[PARequest],
) -> Proportion:
    """Of the planted near-miss spans that reached stage 2 (extracted and stage-1-verified),
    the share stage 2 did not mark ENTAILED. Silver only: near-misses come from manifests.

    A near-miss is a planted span whose role is NEAR_MISS. It reached stage 2 when the
    decision's result for its criterion holds a stage-1-verified span from a real verifier
    that covers it, matched as in evidence_recall. It is caught when none of those is ENTAILED.
    Baselines have no stage 2, so nothing of theirs reaches it."""
    planted_in = {m.case_id for m in manifests}
    by_case = _complete([d for d in decisions if d.case_id in planted_in], planted_in)
    texts = {d.document_id: d.text for c in cases for d in c.documents}

    def staged(e: Evidence) -> bool:  # verified, and judged by a real stage-2 verifier
        return e.span_verified and e.support_verdict != "UNCHECKED" and not is_baseline(e.verifier)

    caught = reached = 0
    for m in manifests:
        results = {r.criterion_id: r for r in by_case[m.case_id].criterion_results}
        for mc in m.criteria:
            result = results.get(mc.criterion_id)
            checked = [e for e in (result.evidence if result else []) if staged(e)]
            for p in mc.planted:
                if p.role != "NEAR_MISS":
                    continue
                text = texts[p.span.document_id]
                covering = [e for e in checked if _recovered(p.span, [e.span], text)]
                if covering:
                    reached += 1
                    caught += all(e.support_verdict != "ENTAILED" for e in covering)
    return wilson(caught, reached)


def near_misses_planted(manifests: Sequence[InjectionManifest]) -> int:
    """Every planted near-miss span, reached or not: reported beside near_miss_catch_rate,
    whose denominator is only those that reached stage 2, so a low citation rate shows."""
    return sum(p.role == "NEAR_MISS" for m in manifests for mc in m.criteria for p in mc.planted)


# ---- Routing metrics (C9.1) -----------------------------------------------------------------


def escalation_precision(
    decisions: Sequence[Decision], gold_outcomes: Mapping[str, Outcome]
) -> Proportion:
    """Of the escalated cases, the share where gold has an unmet, JUDGMENT-typed, or
    conflicting criterion, so a nurse really was needed. Target >= 0.70.

    Read through the tree: the case's gold-derived outcome is ESCALATE, so every satisfying
    path is blocked by such a leaf (§5 rule 2) or a red flag is in doubt (rule 3). A leaf off
    every path doesn't count: tree v1's JUDGMENT leaf C13 sits in every case."""
    by_case = _complete(decisions, gold_outcomes)
    escalated = [c for c, d in by_case.items() if d.outcome == "ESCALATE"]
    return wilson(sum(gold_outcomes[c] == "ESCALATE" for c in escalated), len(escalated))


def red_flag_false_holds(
    decisions: Sequence[Decision],
    gold: Sequence[GoldLabel],
    tree: CriteriaTree,
    *,
    red_flags: Collection[str],
) -> Proportion:
    """Of the cases where gold marks a red-flag leaf MET, the share not auto-approved
    (D-021: a clear red flag approves at once). Reported separately.

    Only cases whose gold-derived outcome is AUTO_APPROVE count: a red flag with no signed
    order (C8) should still be held, so holding it is no false hold."""
    statuses = gold_statuses(tree, gold)
    outcomes = {c: decide.status_outcome(tree, s, red_flags=red_flags)[0]
                for c, s in statuses.items()}  # fmt: skip
    by_case = _complete(decisions, outcomes)
    clear = [
        c for c, s in statuses.items()
        if outcomes[c] == "AUTO_APPROVE" and any(s[f] == "MET" for f in red_flags)
    ]  # fmt: skip
    return wilson(sum(by_case[c].outcome != "AUTO_APPROVE" for c in clear), len(clear))


def cost_and_latency(
    run_log: Sequence[Mapping], cases: Collection[str] | None = None
) -> dict[str, float]:
    """Per-case cost and wall-clock latency: mean, median, p95. Each entry is one case's
    trace line, with `cost_usd` (what its paid calls were charged; free calls cost $0) and
    `seconds`. The p95 is the nearest-rank one. A cached call counts as it ran: near zero.

    One line per case: a repeated `case_id` is refused. With `cases`, the lines must be
    exactly those cases, as `_complete` asks of decisions, so a case that crashed and wasn't
    logged can't quietly drop out of the mean."""
    if not run_log:
        raise ValueError("no cases to measure")
    if missing := [t.get("case_id") for t in run_log if "cost_usd" not in t or "seconds" not in t]:
        raise KeyError(f"cases without cost_usd and seconds, e.g. {missing[:3]}")
    ids = [t.get("case_id") for t in run_log]
    if repeated := sorted({str(i) for i, n in Counter(ids).items() if n > 1 and i is not None}):
        raise ValueError(f"two trace lines for case(s) {repeated[:3]}")
    if cases is not None:
        logged, expected = {i for i in ids if i is not None}, set(cases)
        if unlogged := sorted(expected - logged):
            raise ValueError(f"no trace line for {len(unlogged)} case(s), e.g. {unlogged[:3]}")
        if extra := sorted(logged - expected) or ([None] if None in ids else []):
            raise KeyError(f"trace lines for case(s) outside the scored set, e.g. {extra[:3]}")
    costs, times = [float(t["cost_usd"]) for t in run_log], sorted(t["seconds"] for t in run_log)
    n = len(times)
    return {
        "cases": n,
        "cost_usd_total": sum(costs),
        "cost_usd_mean": sum(costs) / n,
        "seconds_mean": sum(times) / n,
        "seconds_median": statistics.median(times),
        "seconds_p95": times[math.ceil(0.95 * n) - 1],
    }
