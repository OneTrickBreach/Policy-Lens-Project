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
    return decide_case(case, fx.TREE, red_flags=fx.RED_FLAGS, client=client, commit="abc1234",
                       created_at=WHEN)  # fmt: skip


def test_a_perfect_extractor_reaches_every_gold_outcome():
    gold = fx.gold()
    expected = derive_outcomes(fx.TREE, gold, red_flags=fx.RED_FLAGS)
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


# ---- Found by the independent review (Oct 29) ---------------------------------------------


class Garbled(GoldModel):
    """Cites the gold spans, but spoils one: wrong passage ID, or a made-up criterion ID."""

    def __init__(self, labels, target, **change):
        super().__init__(labels)
        self.target, self.change = target, change

    def generate(self, messages, **kwargs):
        answer = json.loads(super().generate(messages, **kwargs).text)
        for item in answer["evidence"]:
            if item["quote"] == self.target:
                item.update(self.change)
        return Reply(json.dumps(answer))


def test_a_refutation_dropped_for_a_bad_passage_id_needs_a_person_not_records():
    # The reviewer's case: the model refuted conservative care but wrote "passage": "1".
    case = next(c for c in fx.cases() if c.case_id == "fx-02-near-miss")
    labels = [g for g in fx.gold() if g.case_id == case.case_id]
    result = run_case(case, Garbled(labels, "Started physical therapy last week.", passage="1"))
    pt = next(r for r in result.decision.criterion_results if r.criterion_id == fx.CONSERVATIVE)
    assert pt.status == "NEEDS_JUDGMENT"  # was NOT_DOCUMENTED, i.e. a records request
    assert result.decision.outcome == "ESCALATE"
    assert fx.CONSERVATIVE in result.extraction.dropped


def test_an_item_for_an_unknown_criterion_leaves_no_silence_behind():
    case = next(c for c in fx.cases() if c.case_id == "fx-02-near-miss")
    labels = [g for g in fx.gold() if g.case_id == case.case_id]
    spoiled = Garbled(labels, "Started physical therapy last week.", criterion_id="C9")
    result = run_case(case, spoiled)
    assert result.extraction.unattributed == 1
    statuses = {r.criterion_id: r.status for r in result.decision.criterion_results}
    assert set(statuses.values()) == {"NEEDS_JUDGMENT"}  # it could have been about any one
    assert result.decision.outcome == "ESCALATE"


def test_a_lost_refutation_with_an_unknown_criterion_cannot_auto_approve():
    # Re-check: in fx-07 the discharge note's refutation tagged an unknown ID left conservative care
    # MET, and the case auto-approved; gold says escalate.
    case = next(c for c in fx.cases() if c.case_id == "fx-07-contradiction")
    labels = [g for g in fx.gold() if g.case_id == case.case_id]
    quote = ("Physical therapy discharge: attended 2 of 12 scheduled visits, then stopped "
             "coming.")  # fmt: skip
    result = run_case(case, Garbled(labels, quote, criterion_id="C9"))
    assert result.decision.outcome == "ESCALATE"
