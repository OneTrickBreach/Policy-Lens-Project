"""Stage 2: verdicts follow the stance's implied claim (§7.3). Fake NLI: no GPU."""

import pytest

from policylens.schemas import Evidence
from policylens.verify.support import judge, premise_for, verify_support
from tests.fixtures import pipeline as fx

P = {"entailment": 0.8, "neutral": 0.15, "contradiction": 0.05}
N = {"entailment": 0.1, "neutral": 0.8, "contradiction": 0.1}
C = {"entailment": 0.05, "neutral": 0.1, "contradiction": 0.85}


@pytest.mark.parametrize(
    ("stance", "probs", "verdict", "score"),
    [
        ("SUPPORTS", P, "ENTAILED", 0.8),
        ("SUPPORTS", C, "CONTRADICTED", 0.05),
        ("SUPPORTS", N, "NOT_ENTAILED", 0.1),
        ("REFUTES", C, "ENTAILED", 0.85),  # it really refutes the claim
        ("REFUTES", P, "CONTRADICTED", 0.05),  # it actually supports the claim
        ("REFUTES", N, "NOT_ENTAILED", 0.1),
    ],
)
def test_the_verdict_is_judged_against_the_claim_the_stance_implies(stance, probs, verdict, score):
    assert judge(stance, probs) == (verdict, pytest.approx(score))


class FakeNLI:
    """Entails when the premise mentions "weeks", contradicts on "denies", else neutral."""

    name = "fake-nli@0"

    def __init__(self):
        self.batches = []

    def probs(self, pairs):
        self.batches.append(list(pairs))
        return [P if "weeks" in p else C if "Denies" in p else N for p, _ in pairs]


def evidence(case, quote, criterion, stance, verified=True):
    doc = next(d for d in case.documents if quote in d.text)
    start = doc.text.index(quote)
    return Evidence(criterion_id=criterion, span=doc.span(start, start + len(quote)),
                    stance=stance, span_verified=verified, support_verdict="UNCHECKED",
                    support_score=None, verifier=None)  # fmt: skip


def test_verified_spans_get_a_verdict_in_one_batch_and_the_rest_stay_unchecked():
    case = next(c for c in fx.cases() if c.case_id == "fx-03-negated-red-flag")
    ev = [
        evidence(case, "Eight weeks of home exercise", fx.CONSERVATIVE, "SUPPORTS"),
        evidence(case, "Denies saddle anesthesia", fx.RED, "REFUTES"),
        evidence(case, "Pain shoots down the left leg", fx.RADICULAR, "SUPPORTS", verified=False),
    ]
    nli = FakeNLI()
    out = verify_support(ev, fx.TREE, case, nli)
    assert [e.support_verdict for e in out] == ["ENTAILED", "ENTAILED", "UNCHECKED"]
    assert out[0].verifier == out[1].verifier == "fake-nli@0" and out[2].verifier is None
    assert out[0].qualifies and out[1].qualifies and not out[2].qualifies
    assert len(nli.batches) == 1 and len(nli.batches[0]) == 2


def test_the_hypothesis_is_the_claim_and_the_premise_is_the_spans_sentence():
    case = next(c for c in fx.cases() if c.case_id == "fx-01-clean")
    e = evidence(case, "six weeks", fx.CONSERVATIVE, "SUPPORTS")  # a fragment
    nli = FakeNLI()
    verify_support([e], fx.TREE, case, nli)
    [(premise, hypothesis)] = nli.batches[0]
    assert hypothesis == fx.TREE.node(fx.CONSERVATIVE).claim
    assert premise == "Completed six weeks of physical therapy and NSAIDs without relief."
    doc = case.documents[0]
    assert premise_for(e.span, doc) in doc.text


def test_a_note_without_sentence_breaks_gives_a_bounded_premise_that_keeps_the_span():
    # Review: lowercase shorthand made the whole 1,877-character note the premise, and the
    # tokenizer's truncation then cut the red-flag span out of what the model read.
    from policylens.schemas import Document

    filler = "pt c/o lbp radiating to l leg, worse w sitting, nsaids prn, f/u 2 wks, "
    text = filler * 12 + "denies saddle anesthesia or bowel/bladder changes, " + filler * 12
    doc = Document.build(kind="note", owner_id="x", text=text.strip(), source="pcp",
                         case_id="x")  # fmt: skip
    start = doc.text.index("denies saddle")
    span = doc.span(start, start + len("denies saddle anesthesia"))
    premise = premise_for(span, doc)
    assert len(premise) <= 400 and span.quote in premise
    assert premise in doc.text and premise == premise.strip()


def test_nothing_verified_means_no_model_call():
    case = fx.cases()[0]
    nli = FakeNLI()
    unverified = evidence(case, "No red flag symptoms.", fx.RED, "REFUTES", verified=False)
    assert verify_support([unverified], fx.TREE, case, nli)[0].support_verdict == "UNCHECKED"
    assert verify_support([], fx.TREE, case, nli) == [] and nli.batches == []


def test_evidence_for_a_node_that_isnt_a_leaf_is_an_error():
    case = fx.cases()[0]
    e = evidence(case, "No red flag symptoms.", "C2.no_red_flag_path", "REFUTES")
    with pytest.raises(KeyError, match="isn't a leaf"):
        verify_support([e], fx.TREE, case, FakeNLI())
