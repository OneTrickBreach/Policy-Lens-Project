"""C10.3's training pairs: NLI labels from silver support labels, onset spans left to code,
hard negatives that never touch a labeled span, duplicates and conflicts."""

from datetime import date

import pytest

from policylens.schemas import Document, GoldLabel, LabeledSpan, PARequest, canonical_text
from policylens.train import verifier_data as vd
from tests.fixtures import pipeline as fx


@pytest.mark.parametrize(
    ("stance", "support", "label"),
    [
        ("SUPPORTS", "ENTAILED", "entailment"),
        ("SUPPORTS", "CONTRADICTED", "contradiction"),
        ("REFUTES", "ENTAILED", "contradiction"),
        ("REFUTES", "CONTRADICTED", "entailment"),
        ("SUPPORTS", "NOT_ENTAILED", "neutral"),
        ("REFUTES", "NOT_ENTAILED", "neutral"),
    ],
)
def test_the_nli_label_is_what_the_span_does_to_the_claim(stance, support, label):
    assert vd.nli_label(stance, support) == label


def test_one_pair_per_labeled_span_with_the_pipelines_premise_and_the_claim():
    cases, labels = fx.cases(), fx.gold()
    pairs, counts = vd.silver_pairs(cases, labels, fx.TREE)
    claims = {leaf.id: leaf.claim for leaf in fx.TREE.leaves()}
    spans = {(g.case_id, g.criterion_id, e.span.quote) for g in labels for e in g.evidence}
    assert all(p.hypothesis == claims[p.criterion_id] for p in pairs)
    # Each premise holds its span (the span's own sentence, as stage 2 sends it).
    assert all(any(q in p.premise for c, k, q in spans if (c, k) == (p.case_id, p.criterion_id))
               for p in pairs)  # fmt: skip
    # "No red flag symptoms." is the same pair in five cases: kept once.
    assert counts["duplicates_merged"] == 4
    assert counts["conflicting_dropped"] == 0
    assert {p.label for p in pairs} == {"entailment", "contradiction"}


def test_labels_of_other_cases_are_ignored():
    cases = [c for c in fx.cases() if c.case_id == "fx-01-clean"]
    pairs, _ = vd.silver_pairs(cases, fx.gold(), fx.TREE)
    assert {p.case_id for p in pairs} == {"fx-01-clean"}


def test_a_pair_whose_labels_disagree_is_dropped_never_guessed():
    a = vd.Pair("c1", "C1", "same text", "claim", "entailment", "silver")
    b = vd.Pair("c2", "C1", "same text", "claim", "neutral", "silver")
    c = vd.Pair("c3", "C1", "other text", "claim", "neutral", "silver")
    kept, dropped = vd.dedupe([a, b, c])
    assert kept == [c] and dropped == 2


def _onset_case() -> tuple[PARequest, GoldLabel]:
    text = canonical_text("Low back pain began on 2026-09-25. Six weeks of physical therapy.")
    doc = Document.build(kind="note", owner_id="onset-0", text=text, source="pcp_visit",
                         case_id="onset")  # fmt: skip
    case = PARequest(case_id="onset", patient_id="p-onset", pool="silver", split="dev",
                     procedure="lumbar_spine_mri", requested_on=date(2026, 10, 1),
                     documents=[doc],
                     generator={"model": "test", "prompt_version": "none"})  # fmt: skip
    quote = "Low back pain began on 2026-09-25."
    start = text.index(quote)
    label = GoldLabel(case_id="onset", criterion_id=fx.CONSERVATIVE, status="NOT_MET",
                      evidence=[LabeledSpan(span=doc.span(start, start + len(quote)),
                                            stance="REFUTES", support="ENTAILED")],
                      annotator="silver:test", labeled_on=date(2026, 10, 28))  # fmt: skip
    return case, label


def test_a_span_the_onset_check_reads_never_reaches_the_model():
    case, label = _onset_case()
    pairs, counts = vd.silver_pairs([case], [label], fx.TREE)
    assert pairs == [] and counts["onset_check_skipped"] == 1


def test_hard_negatives_never_touch_or_repeat_a_labeled_span():
    cases, labels = fx.cases(), fx.gold()
    negs = vd.hard_negatives(cases, labels, fx.TREE, seed=1, per_leaf=3)
    assert negs and all(n.label == "neutral" and n.source == "hard_negative" for n in negs)
    quotes = {(g.case_id, g.criterion_id): [e.span.quote for e in g.evidence] for g in labels}
    for n in negs:
        for q in quotes[(n.case_id, n.criterion_id)]:
            assert q not in n.premise and n.premise not in q
    # Only (case, leaf) pairs that have a labeled span get negatives.
    assert {(n.case_id, n.criterion_id) for n in negs} <= {k for k, v in quotes.items() if v}


def test_hard_negatives_are_seeded():
    cases, labels = fx.cases(), fx.gold()
    one = vd.hard_negatives(cases, labels, fx.TREE, seed=7, per_leaf=1)
    assert one == vd.hard_negatives(cases, labels, fx.TREE, seed=7, per_leaf=1)


def test_training_pairs_never_relabel_a_silver_premise_as_a_negative():
    cases, labels = fx.cases(), fx.gold()
    pairs, counts = vd.training_pairs(cases, labels, fx.TREE, seed=3, per_leaf=3)
    seen: dict[tuple[str, str], set[str]] = {}
    for p in pairs:
        seen.setdefault((p.premise, p.hypothesis), set()).add(p.label)
    assert all(len(v) == 1 for v in seen.values())
    assert counts["hard_negatives"] == sum(p.source == "hard_negative" for p in pairs)


def test_an_unknown_label_is_refused():
    with pytest.raises(ValueError, match="isn't one of"):
        vd.Pair("c", "C1", "p", "h", "ENTAILED", "silver")
