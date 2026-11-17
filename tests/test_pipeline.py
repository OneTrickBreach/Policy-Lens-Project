"""PolicyLens v0 end to end on the fixtures, with fake models: no GPU, no network."""

import json
import re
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


def pipeline(client, tmp_path, nli=None, stage2="gate", threshold=0.0):
    retriever = HybridRetriever(FakeEmbedder(), WordOverlap(), k=5,
                                cache=EmbeddingCache(tmp_path))  # fmt: skip
    # These tests check the decision rules with stage 2 gating approval and rule 5 never
    # binding (threshold 0); the advisory mode (D-047) and rule 5 have their own tests below.
    return Pipeline(retriever, nli or GoldNLI(), client=client, stage2=stage2,
                    threshold=threshold)  # fmt: skip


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
    # fx-04: only sample 0 cites the red flag; the others say nothing. Rule 3: a nurse.
    full = labels_of("fx-04-red-flag")
    quiet = labels_of("fx-04-red-flag", without={fx.RED})
    r = decide("fx-04-red-flag", PerSample(GoldModel(full), GoldModel(quiet), GoldModel(quiet)),
               tmp_path)  # fmt: skip
    red = next(c for c in r.decision.criterion_results if c.criterion_id == fx.RED)
    assert r.sample_statuses[fx.RED] == ["MET", "NOT_DOCUMENTED", "NOT_DOCUMENTED"]
    assert red.status == "NEEDS_JUDGMENT" and r.decision.outcome == "ESCALATE"


def test_refuted_versus_silent_is_not_a_doubtful_red_flag(tmp_path):
    # Review: rule 3 fired on NOT_MET vs NOT_DOCUMENTED, where no sample suggests a red flag.
    full = labels_of("fx-05-silent")
    quiet = labels_of("fx-05-silent", without={fx.RED})
    r = decide("fx-05-silent", PerSample(GoldModel(full), GoldModel(quiet), GoldModel(quiet)),
               tmp_path)  # fmt: skip
    assert r.decision.outcome == "INSUFFICIENT_DOCUMENTATION"  # its gold outcome


# ---- Found by the independent review (Oct 29) ---------------------------------------------

DISCHARGE = "Physical therapy discharge: attended 2 of 12 scheduled visits, then stopped coming."


def test_a_refutation_stage_2_cannot_confirm_blocks_approval(tmp_path):
    # All samples cite both PT spans; the NLI reads the discharge note as neutral. Conservative
    # care is MET on the support, but an unconfirmed refutation sits beside it: a nurse.
    model = GoldModel(labels_of("fx-07-contradiction"))
    r = decide("fx-07-contradiction", model, tmp_path, nli=GoldNLI(neutral_for={DISCHARGE}))
    pt = next(c for c in r.decision.criterion_results if c.criterion_id == fx.CONSERVATIVE)
    assert pt.status == "MET"
    assert sorted(e.support_verdict for e in pt.evidence) == ["ENTAILED", "NOT_ENTAILED"]
    assert r.decision.outcome == "ESCALATE"  # was AUTO_APPROVE


def test_a_paraphrased_red_flag_is_a_nurses_call_not_a_records_request(tmp_path):
    from tests.baselines.test_b1 import Garbled

    labels = labels_of("fx-04-red-flag")
    quote = next(e.span.quote for g in labels for e in g.evidence)
    model = Garbled(labels, quote, quote="Patient has urinary retention and saddle numbness.")
    r = decide("fx-04-red-flag", model, tmp_path)
    red = next(c for c in r.decision.criterion_results if c.criterion_id == fx.RED)
    assert red.rejected and red.status == "NEEDS_JUDGMENT"
    assert r.decision.outcome == "ESCALATE"  # was INSUFFICIENT_DOCUMENTATION for the red flag
    assert r.decision.confidence_components.all_spans_verified is False


def test_a_paraphrased_refutation_is_not_read_as_silence(tmp_path):
    from tests.baselines.test_b1 import Garbled

    labels = labels_of("fx-02-near-miss")
    model = Garbled(labels, "Started physical therapy last week.",
                    quote="Started PT recently.")  # fmt: skip
    r = decide("fx-02-near-miss", model, tmp_path)
    pt = next(c for c in r.decision.criterion_results if c.criterion_id == fx.CONSERVATIVE)
    assert pt.status == "NEEDS_JUDGMENT"  # not NOT_DOCUMENTED (D-002)
    assert r.decision.outcome == "ESCALATE"


def test_nothing_is_approved_on_a_single_working_sample(tmp_path):
    good = GoldModel(labels_of("fx-04-red-flag"))
    r = decide("fx-04-red-flag", PerSample(good, Fails(), Fails()), tmp_path)
    assert r.decision.outcome == "ESCALATE"  # was AUTO_APPROVE at confidence 0.00


def test_confidence_is_measured_on_the_path_the_decision_rests_on(tmp_path):
    r = decide("fx-04-red-flag", GoldModel(labels_of("fx-04-red-flag")), tmp_path)
    assert r.decision.outcome == "AUTO_APPROVE"
    c = r.decision.confidence_components
    # The red-flag path alone: its retrieval agreement, not the silent conservative-care path's.
    assert c.retrieval_agreement == pytest.approx(r.agreement[fx.RED])
    assert c.self_consistency == 1.0 and c.all_spans_verified is True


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


# ---- Found by the verification pass (Oct 29) ----------------------------------------------


class Cites:
    """Cites fixed items. Each is (criterion, text to find the passage by, quote to write,
    stance); writing something other than the passage text is a paraphrase."""

    def __init__(self, *items):
        self.items = items

    def generate(self, messages, **kwargs):
        prompt = messages[-1]["content"]
        passages = dict(re.findall(r"\[(P\d+)\]\n(.*?)(?=\n\n|\Z)", prompt, re.DOTALL))
        out = []
        for criterion, anchor, quote, stance in self.items:
            pid = next(p for p, text in passages.items() if anchor in text)
            out.append({"criterion_id": criterion, "passage": pid, "quote": quote,
                        "stance": stance})  # fmt: skip
        return Reply(json.dumps({"evidence": out}))


def test_a_paraphrased_refutation_beside_a_verbatim_support_does_not_approve(tmp_path):
    # Re-check N1: every sample paraphrases the discharge note; the support is verbatim.
    support = "Patient reports completing six weeks of physical therapy."
    model = Cites(
        (fx.RED, "No red flag symptoms.", "No red flag symptoms.", "REFUTES"),
        (fx.CONSERVATIVE, support, support, "SUPPORTS"),
        (fx.CONSERVATIVE, "discharge", "PT discharge: came to 2 of 12 visits.", "REFUTES"),
        (fx.RADICULAR, "Leg pain below the knee.", "Leg pain below the knee.", "SUPPORTS"),
    )
    r = decide("fx-07-contradiction", model, tmp_path)
    pt = next(c for c in r.decision.criterion_results if c.criterion_id == fx.CONSERVATIVE)
    assert pt.rejected and pt.status == "NEEDS_JUDGMENT"
    assert r.decision.outcome == "ESCALATE"  # was AUTO_APPROVE at confidence 0.75


def test_a_paraphrased_red_flag_beside_a_template_denial_is_a_nurses_call(tmp_path):
    # Re-check N2: "No red flag symptoms." is verified; the new red flag in the addendum is
    # paraphrased. The red flag reads NOT_MET, but a lost support could change that.
    from tests.verify.test_span import doc_of, make_case

    note = ("Low back pain. No red flag symptoms. Completed six weeks of physical therapy.\n"
            "Addendum: new urinary retention and saddle anesthesia this morning.")  # fmt: skip
    case = make_case(doc_of(note))
    model = Cites(
        (fx.RED, "No red flag symptoms.", "No red flag symptoms.", "REFUTES"),
        (fx.RED, "Addendum", "New urinary retention with saddle numbness.", "SUPPORTS"),
    )
    r = pipeline(model, tmp_path).decide_case(case, fx.TREE, red_flags=fx.RED_FLAGS,
                                             commit="abc1234", created_at=WHEN)  # fmt: skip
    red = next(c for c in r.decision.criterion_results if c.criterion_id == fx.RED)
    assert red.status == "NEEDS_JUDGMENT"
    assert r.decision.outcome == "ESCALATE"  # was INSUFFICIENT_DOCUMENTATION


def test_a_path_only_one_sample_sees_does_not_approve(tmp_path):
    # Re-check: with three working samples, a criterion only one of them reads MET used to
    # approve at confidence 0.00.
    full = labels_of("fx-01-clean")
    blind = labels_of("fx-01-clean", without={fx.CONSERVATIVE})
    r = decide("fx-01-clean", PerSample(GoldModel(full), GoldModel(blind), GoldModel(blind)),
               tmp_path)  # fmt: skip
    assert r.sample_statuses[fx.CONSERVATIVE] == ["MET", "NOT_DOCUMENTED", "NOT_DOCUMENTED"]
    assert r.decision.outcome != "AUTO_APPROVE"


def test_with_stage_2_advisory_nothing_approves_and_every_other_outcome_stands(tmp_path):
    from policylens.pipeline import STAGE2_MODE

    # D-047 made it advisory; D-056 (accepted Nov 17) returns it to gating with v1's checkpoint
    assert STAGE2_MODE == "gate"
    approved = 0
    for case in fx.cases():
        gated = pipeline(GoldModel(labels_of(case.case_id)), tmp_path / "g").decide_case(
            case, fx.TREE, red_flags=fx.RED_FLAGS, commit="abc1234", created_at=WHEN
        )
        advised = pipeline(
            GoldModel(labels_of(case.case_id)), tmp_path / "a", stage2="advisory"
        ).decide_case(case, fx.TREE, red_flags=fx.RED_FLAGS, commit="abc1234", created_at=WHEN)
        approved += gated.decision.outcome == "AUTO_APPROVE"
        expected = "ESCALATE" if gated.decision.outcome == "AUTO_APPROVE" else None
        assert advised.decision.outcome == (expected or gated.decision.outcome)
        assert advised.decision.criterion_results == gated.decision.criterion_results
        assert advised.decision.provenance.prompt_versions["stage2_mode"] == "advisory"
    assert approved  # the fixtures have cases stage 2 would approve
    with pytest.raises(ValueError, match="stage2 must be one of"):
        pipeline(Cites("x"), tmp_path / "b", stage2="off")


# ---- Rule 5 and confidence v1 (C10.2, D-055) ----------------------------------------------


def _clean(tmp_path, **kw):
    case = next(c for c in fx.cases() if c.case_id == "fx-01-clean")
    return pipeline(GoldModel(labels_of(case.case_id)), tmp_path, **kw).decide_case(
        case, fx.TREE, red_flags=fx.RED_FLAGS, commit="abc1234", created_at=WHEN
    )


def test_a_would_be_approval_below_the_threshold_escalates(tmp_path):
    clean = _clean(tmp_path / "a")
    assert clean.decision.outcome == "AUTO_APPROVE"
    above = clean.decision.confidence + 1e-9
    held = _clean(tmp_path / "b", threshold=above)
    assert held.decision.outcome == "ESCALATE"
    assert held.decision.criterion_results == clean.decision.criterion_results
    assert _clean(tmp_path / "c", threshold=clean.decision.confidence).decision.outcome == (
        "AUTO_APPROVE")  # fmt: skip


def test_a_verifier_with_no_recorded_threshold_approves_nothing(tmp_path):
    from policylens.decide import thresholds

    assert GoldNLI.name not in thresholds.OPERATING_POINTS
    r = _clean(tmp_path, threshold=None)  # None: the recorded operating point, here none
    assert r.decision.outcome == "ESCALATE"
    assert r.decision.provenance.prompt_versions["confidence"] == "confidence-v1"


def test_confidence_is_zero_when_a_citation_on_the_path_failed_stage_1():
    from policylens.decide import confidence
    from policylens.schemas import ConfidenceComponents

    ok = ConfidenceComponents(typed_fraction=1.0, retrieval_agreement=0.6, self_consistency=1.0,
                              all_spans_verified=True, min_support_score=0.9)  # fmt: skip
    assert confidence.confidence(ok) == 0.6
    assert confidence.confidence(ok.model_copy(update={"all_spans_verified": False})) == 0.0
    none = ok.model_copy(update={"min_support_score": None, "retrieval_agreement": 1.0})
    assert confidence.confidence(none) == 1.0  # no support score: it doesn't lower it
