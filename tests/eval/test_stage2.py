"""C9.3: stage 2 against gold support labels, on the fixtures with fake NLI models."""

from policylens.eval import stage2
from tests.fixtures import pipeline as fx
from tests.test_pipeline import GoldNLI, N


class Neutral:
    name = "neutral@0"

    def probs(self, pairs):
        return [N for _ in pairs]


def test_a_stage_2_that_reads_spans_as_gold_does_never_disagrees():
    rows = stage2.judged(fx.TREE, fx.cases(), fx.gold(), GoldNLI())
    assert rows and {r["gold"] for r in rows} == {"ENTAILED"}
    result = stage2.summarize(rows)
    assert result["gating_leaves"]["disagreement"]["successes"] == 0
    assert result["rule"]["advisory"] is False
    assert result["rule"]["interval_clear_of_the_line"] is (
        result["gating_leaves"]["disagreement"]["high"] <= stage2.ADVISORY_ABOVE
    )


def test_one_that_accepts_nothing_rejects_every_gold_support_and_turns_advisory():
    rows = stage2.judged(fx.TREE, fx.cases(), fx.gold(), Neutral())
    result = stage2.summarize(rows)
    head = result["gating_leaves"]
    assert head["false_rejection"]["point"] == 1.0 and head["disagreement"]["point"] == 1.0
    assert head["false_acceptance"]["n"] == 0  # gold rejected nothing here
    assert result["rule"]["advisory"] is True
    assert result["confusion"] == {"ENTAILED": {"NOT_ENTAILED": head["spans"]}}


def test_a_span_the_person_rejected_that_stage_2_accepts_is_a_false_acceptance():
    labels = fx.gold()
    target = next(g for g in labels if g.evidence and g.evidence[0].stance == "SUPPORTS")
    rejected = target.evidence[0].model_copy(update={"support": "NOT_ENTAILED"})
    near_miss = target.model_copy(update={"evidence": [rejected]})
    rows = stage2.judged(fx.TREE, fx.cases(), [near_miss], GoldNLI())
    head = stage2.summarize(rows)["gating_leaves"]
    assert head["false_acceptance"] == {**head["false_acceptance"], "successes": 1, "n": 1}
    assert head["disagreement"]["successes"] == 1


def test_judgment_leaves_are_reported_apart_from_the_headline():
    rows = [
        {"gates": True, "gold": "ENTAILED", "verdict": "ENTAILED", "stance": "SUPPORTS",
         "verifier": "nli", "criterion_id": "a", "annotator": "x"},
        {"gates": False, "gold": "ENTAILED", "verdict": "NOT_ENTAILED", "stance": "SUPPORTS",
         "verifier": "nli", "criterion_id": "j", "annotator": "x"},
    ]  # fmt: skip
    result = stage2.summarize(rows, unblinded=("x",))
    assert result["gating_leaves"]["spans"] == 1 and result["all_leaves"]["spans"] == 2
    assert result["gating_leaves"]["disagreement"]["successes"] == 0
    assert set(result["by_criterion"]) == {"a", "j"} and result["spans_from_unblinded"] == 2
