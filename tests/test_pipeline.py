"""PolicyLens v0 end to end on the fixtures, with fake models: no GPU, no network."""

import json
from datetime import datetime

import pytest

from policylens.eval.derive import derive_outcomes
from policylens.llm import LLMError
from policylens.pipeline import Pipeline
from policylens.retrieval.dense import EmbeddingCache
from policylens.retrieval.hybrid import HybridRetriever
from policylens.schemas import Decision
from tests.baselines.test_b1 import GoldModel
from tests.extract.test_spans import Reply
from tests.fixtures import pipeline as fx
from tests.retrieval.test_dense import FakeEmbedder
from tests.retrieval.test_hybrid import WordOverlap

WHEN = datetime(2026, 10, 29, 2, 0)
P = {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}
N = {"entailment": 0.05, "neutral": 0.9, "contradiction": 0.05}
C = {"entailment": 0.05, "neutral": 0.05, "contradiction": 0.9}


class GoldNLI:
    """Judges a premise the way gold does: entailment for a gold support it contains,
    contradiction for a gold refutation, neutral otherwise."""

    name = "gold-nli@0"

    def __init__(self, neutral_for=()):
        self.gold = [(e.span.quote, e.stance) for g in fx.gold() for e in g.evidence]
        self.neutral_for = set(neutral_for)

    def probs(self, pairs):
        out = []
        for premise, _ in pairs:
            hit = [s for q, s in self.gold if q in premise and q not in self.neutral_for]
            out.append(P if "SUPPORTS" in hit else C if "REFUTES" in hit else N)
        return out


class PerSample:
    """Answers per sample index: `by_sample[i]` is a client for sample i."""

    def __init__(self, *by_sample):
        self.by_sample = by_sample

    def generate(self, messages, **kwargs):
        return self.by_sample[kwargs["sample_index"]].generate(messages, **kwargs)


class Fails:
    def generate(self, messages, **kwargs):
        raise LLMError("upstream down")


def labels_of(case_id, *, without=()):
    return [g for g in fx.gold() if g.case_id == case_id and g.criterion_id not in without]


def pipeline(client, tmp_path, nli=None):
    retriever = HybridRetriever(FakeEmbedder(), WordOverlap(), k=5,
                                cache=EmbeddingCache(tmp_path))  # fmt: skip
    return Pipeline(retriever, nli or GoldNLI(), client=client)


def decide(case_id, client, tmp_path, nli=None):
    case = next(c for c in fx.cases() if c.case_id == case_id)
    return pipeline(client, tmp_path, nli).decide_case(
        case, fx.TREE, red_flags=fx.RED_FLAGS, commit="abc1234", created_at=WHEN
    )


def test_perfect_extraction_and_verification_reach_every_gold_outcome(tmp_path):
    expected = derive_outcomes(fx.TREE, fx.gold(), red_flags=fx.RED_FLAGS)
    for case in fx.cases():
        r = decide(case.case_id, GoldModel(labels_of(case.case_id)), tmp_path)
        assert isinstance(r.decision, Decision)
        assert r.decision.outcome == expected[case.case_id], case.case_id
        components = r.decision.confidence_components
        assert components.self_consistency == 1.0  # three identical samples
        assert 0.0 <= r.decision.confidence <= 1.0
        assert r.decision.provenance.models["stage2"] == "gold-nli@0"


def test_a_refutation_only_one_sample_finds_still_blocks_approval(tmp_path):
    # B1, with one sample, approves the contradiction case. Here sample 1 finds the discharge
    # note, so conservative care has support and refutation: a nurse decides.
    full = labels_of("fx-07-contradiction")
    blind = [g for g in full if g.criterion_id != fx.CONSERVATIVE] + [
        g.model_copy(update={"evidence": g.evidence[:1], "status": "MET"})
        for g in full if g.criterion_id == fx.CONSERVATIVE
    ]  # fmt: skip
    client = PerSample(GoldModel(blind), GoldModel(full), GoldModel(blind))
    r = decide("fx-07-contradiction", client, tmp_path)
    assert r.decision.outcome == "ESCALATE"
    assert r.sample_statuses[fx.CONSERVATIVE] == ["MET", "NEEDS_JUDGMENT", "MET"]
    assert r.decision.confidence_components.self_consistency < 1.0


def test_samples_that_disagree_on_a_red_flag_send_the_case_to_a_nurse(tmp_path):
    # fx-05: only sample 0 cites "No red flag symptoms." The red flag reads NOT_MET in the
    # union, but the samples disagree on it: rule 3, never a records request.
    full = labels_of("fx-05-silent")
    quiet = labels_of("fx-05-silent", without={fx.RED})
    r = decide("fx-05-silent", PerSample(GoldModel(full), GoldModel(quiet), GoldModel(quiet)),
               tmp_path)  # fmt: skip
    red = next(c for c in r.decision.criterion_results if c.criterion_id == fx.RED)
    assert red.status == "NEEDS_JUDGMENT" and r.decision.outcome == "ESCALATE"


def test_every_sample_failing_escalates_and_one_failure_does_not_stop_a_decision(tmp_path):
    r = decide("fx-01-clean", Fails(), tmp_path)
    assert r.decision.outcome == "ESCALATE"
    assert {c.status for c in r.decision.criterion_results} == {"NEEDS_JUDGMENT"}
    good = GoldModel(labels_of("fx-01-clean"))
    r = decide("fx-01-clean", PerSample(good, Fails(), good), tmp_path)
    assert r.decision.outcome == "AUTO_APPROVE"
    assert sum(1 for s in r.samples if s.failed) == 1


def test_a_near_miss_stage_2_rejects_needs_a_person_and_the_decision_stays_valid(tmp_path):
    # The model cites the near-miss as support; stage 2 doesn't accept it. Under section 5
    # alone that would be NOT_DOCUMENTED, which the schema refuses with verified evidence.
    near = "Started physical therapy last week."
    model = GoldModel([g.model_copy(update={"evidence": [
        e.model_copy(update={"stance": "SUPPORTS"}) for e in g.evidence]})
        for g in labels_of("fx-02-near-miss")])  # fmt: skip
    r = decide("fx-02-near-miss", model, tmp_path, nli=GoldNLI(neutral_for={near}))
    pt = next(c for c in r.decision.criterion_results if c.criterion_id == fx.CONSERVATIVE)
    assert pt.status == "NEEDS_JUDGMENT"
    assert [e.support_verdict for e in pt.evidence] == ["NOT_ENTAILED"]
    assert r.decision.outcome == "ESCALATE"


def test_an_invented_quote_is_rejected_once_however_many_samples_invent_it(tmp_path):
    quote = "Completed eight weeks of physical therapy."
    invent = {"criterion_id": fx.CONSERVATIVE, "passage": "P1", "quote": quote,
              "stance": "SUPPORTS"}  # fmt: skip
    model = GoldModel(labels_of("fx-05-silent"), invent=invent)
    r = decide("fx-05-silent", model, tmp_path)
    pt = next(c for c in r.decision.criterion_results if c.criterion_id == fx.CONSERVATIVE)
    assert [x.reason for x in pt.rejected] == ["not_found"] and r.rejected == 1


def test_bad_red_flags_fail_before_any_call(tmp_path):
    calls = []

    class Recording:
        def generate(self, messages, **kwargs):
            calls.append(kwargs)
            return Reply(json.dumps({"evidence": []}))

    with pytest.raises(ValueError, match="aren't leaves"):
        case = fx.cases()[0]
        pipeline(Recording(), tmp_path).decide_case(case, fx.TREE, red_flags=["C9.no"],
                                                    commit="abc1234")  # fmt: skip
    assert calls == []
