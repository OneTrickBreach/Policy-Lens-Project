"""B1 end to end on the fixtures, with fake models: no network, no credit."""

import json
import re
from datetime import datetime

from policylens.baselines import is_baseline
from policylens.baselines.b1_naive import VERIFIER, decide_case
from policylens.eval.derive import derive_outcomes
from policylens.llm import LLMError
from policylens.schemas import Decision
from tests.extract.test_spans import FakeModel, Reply
from tests.fixtures import pipeline as fx

WHEN = datetime(2026, 10, 28, 12, 0)


class GoldModel:
    """A model that cites exactly the gold spans of its case, from whichever passage holds
    them: what a perfect extractor would say."""

    def __init__(self, labels, invent=None):
        self.labels, self.invent = labels, invent

    def generate(self, messages, **kwargs):
        prompt = messages[-1]["content"]
        passages = dict(re.findall(r"\[(P\d+)\]\n(.*?)(?=\n\n|\Z)", prompt, re.DOTALL))
        items = [
            {"criterion_id": g.criterion_id, "passage": pid, "quote": e.span.quote,
             "stance": e.stance}
            for g in self.labels
            for e in g.evidence
            for pid, text in passages.items()
            if e.span.quote in text
        ]  # fmt: skip
        if self.invent:
            items.append(self.invent)
        return Reply(json.dumps({"evidence": items}))


def run_case(case, client):
    return decide_case(case, fx.TREE, client=client, commit="abc1234", created_at=WHEN)


def test_a_perfect_extractor_reaches_every_gold_outcome():
    gold = fx.gold()
    expected = derive_outcomes(fx.TREE, gold)
    for case in fx.cases():
        labels = [g for g in gold if g.case_id == case.case_id]
        result = run_case(case, GoldModel(labels))
        assert isinstance(result.decision, Decision)
        assert result.decision.outcome == expected[case.case_id], case.case_id
        assert result.rejected == 0 and result.extraction.failed is None


def test_accepted_spans_carry_b1s_own_verdict_not_a_stage_2():
    case = fx.cases()[0]
    labels = [g for g in fx.gold() if g.case_id == case.case_id]
    d = run_case(case, GoldModel(labels)).decision
    spans = [e for r in d.criterion_results for e in r.evidence]
    assert spans and all(e.verifier == VERIFIER and is_baseline(e.verifier) for e in spans)
    assert d.provenance.models["extraction"] == "nvidia/nemotron-3.5-lightning:free"


def test_an_invented_quote_is_rejected_by_stage_1_and_cited_nowhere():
    case = fx.cases()[4]  # fx-05-silent: nothing about physical therapy
    invent = {
        "criterion_id": fx.CONSERVATIVE,
        "passage": "P1",
        "quote": "Completed eight weeks of physical therapy.",
        "stance": "SUPPORTS",
    }
    labels = [g for g in fx.gold() if g.case_id == case.case_id]
    result = run_case(case, GoldModel(labels, invent=invent))
    pt = next(r for r in result.decision.criterion_results if r.criterion_id == fx.CONSERVATIVE)
    assert pt.status == "NOT_DOCUMENTED" and pt.evidence == []
    assert [r.reason for r in pt.rejected] == ["not_found"] and result.rejected == 1
    assert result.decision.outcome == "INSUFFICIENT_DOCUMENTATION"


def test_a_failed_extraction_escalates_every_case_never_asks_for_records():
    for case in fx.cases():
        result = run_case(case, FakeModel(error=LLMError("upstream down")))
        assert result.decision.outcome == "ESCALATE", case.case_id
        assert result.extraction.failed
        assert {r.status for r in result.decision.criterion_results} == {"NEEDS_JUDGMENT"}


def test_a_model_that_finds_nothing_leaves_silence_as_not_documented():
    result = run_case(fx.cases()[0], FakeModel('{"evidence": []}'))
    assert {r.status for r in result.decision.criterion_results} == {"NOT_DOCUMENTED"}
    assert result.decision.outcome == "INSUFFICIENT_DOCUMENTATION"
