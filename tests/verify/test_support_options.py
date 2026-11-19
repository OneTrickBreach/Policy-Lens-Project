"""Card F2's baseline options in stage 2: hypothesis templates and verdict mappings. The
defaults are support-v1, so nothing logged moves."""

import itertools

import pytest

from policylens.criteria import hypotheses
from policylens.verify import support
from tests.fixtures import pipeline as fx
from tests.verify.test_support import evidence

GRID = [0.0, 0.05, 0.15, 0.3, 0.45, 0.6, 0.9]
PROBS = [
    {"entailment": e, "neutral": n, "contradiction": c}
    for e, n, c in itertools.product(GRID, GRID, GRID)
    if e + n + c > 0
]


@pytest.mark.parametrize("stance", ["SUPPORTS", "REFUTES"])
def test_claim_and_argmax_are_support_v1_on_every_input(stance):
    for p in PROBS:
        assert support.verdict(stance, p) == support.judge(stance, p), p


def test_the_negation_template_entails_a_refuting_span_on_entailment():
    p = {"entailment": 0.8, "neutral": 0.1, "contradiction": 0.1}
    assert support.verdict("REFUTES", p, template="negation") == ("ENTAILED", 0.8)
    assert support.verdict("REFUTES", p, template="claim") == ("CONTRADICTED", 0.1)
    flipped = {"entailment": 0.1, "neutral": 0.1, "contradiction": 0.8}
    assert support.verdict("REFUTES", flipped, template="negation") == ("CONTRADICTED", 0.1)
    # a supporting span reads the claim under every template
    assert support.verdict("SUPPORTS", p, template="negation") == ("ENTAILED", 0.8)


def test_the_margin_mapping_turns_a_narrow_entailment_into_not_entailed():
    narrow = {"entailment": 0.5, "neutral": 0.35, "contradiction": 0.15}  # leads by 0.15
    wide = {"entailment": 0.6, "neutral": 0.3, "contradiction": 0.1}  # leads by 0.3
    assert support.verdict("SUPPORTS", narrow, mapping="margin") == ("NOT_ENTAILED", 0.5)
    assert support.verdict("SUPPORTS", narrow) == ("ENTAILED", 0.5)
    assert support.verdict("SUPPORTS", wide, mapping="margin") == ("ENTAILED", 0.6)
    # it never touches a CONTRADICTED or NOT_ENTAILED verdict
    against = {"entailment": 0.3, "neutral": 0.25, "contradiction": 0.45}
    assert support.verdict("SUPPORTS", against, mapping="margin") == ("CONTRADICTED", 0.3)


def test_unknown_options_are_refused():
    p = PROBS[5]
    with pytest.raises(ValueError, match="mapping"):
        support.verdict("SUPPORTS", p, mapping="vote")
    with pytest.raises(ValueError, match="template"):
        support.verdict("SUPPORTS", p, template="question")
    case = fx.cases()[0]
    with pytest.raises(ValueError, match="template must be one of"):
        support.verify_support([], fx.TREE, case, Recording(), template="question")


class Recording:
    """An NLI scorer that keeps the pairs it was sent and answers entailment."""

    name = "recording@0"

    def __init__(self):
        self.pairs = []

    def probs(self, pairs):
        self.pairs += list(pairs)
        return [{"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05} for _ in pairs]


def test_the_template_decides_the_hypothesis_stage_2_sends(monkeypatch):
    fake = {"tree_version": "v0", "frame": "The chart shows that ",
            "negations": {leaf.id: f"Not: {leaf.claim}" for leaf in fx.TREE.leaves()}}  # fmt: skip
    monkeypatch.setattr(hypotheses, "load_hypotheses", lambda version: fake)
    case = next(c for c in fx.cases() if c.case_id == "fx-03-negated-red-flag")
    ev = [evidence(case, "Eight weeks of home exercise", fx.CONSERVATIVE, "SUPPORTS"),
          evidence(case, "Denies saddle anesthesia", fx.RED, "REFUTES")]  # fmt: skip
    claims = {leaf.id: leaf.claim for leaf in fx.TREE.leaves()}
    sent = {}
    for template in hypotheses.TEMPLATES:
        scorer = Recording()
        out = support.verify_support(ev, fx.TREE, case, scorer, template=template)
        sent[template] = [h for _, h in scorer.pairs]
        if template == "negation":  # the refuting span, read against its negation, is entailed
            assert [e.support_verdict for e in out] == ["ENTAILED", "ENTAILED"]
    assert sent["claim"] == [claims[fx.CONSERVATIVE], claims[fx.RED]]
    assert sent["negation"] == [claims[fx.CONSERVATIVE], f"Not: {claims[fx.RED]}"]
    assert all(h.startswith("The chart shows that ") for h in sent["framed"])


def test_the_defaults_send_and_judge_exactly_what_support_v1_does():
    case = next(c for c in fx.cases() if c.case_id == "fx-03-negated-red-flag")
    ev = [evidence(case, "Denies saddle anesthesia", fx.RED, "REFUTES")]
    a, b = Recording(), Recording()
    plain = support.verify_support(ev, fx.TREE, case, a)
    explicit = support.verify_support(ev, fx.TREE, case, b, template="claim", mapping="argmax")
    assert plain == explicit and a.pairs == b.pairs
    assert plain[0].support_verdict == "CONTRADICTED"  # entailment on a REFUTES span
