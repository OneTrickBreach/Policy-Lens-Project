"""C9.1's metrics on hand-built decisions over the pipeline fixtures (PLAN.md §11.1).

The fixtures' gold has 18 ENTAILED spans: 10 SUPPORTS and 8 REFUTES. `fixture_run` cites
exactly those, each ENTAILED, so every count below can be checked by hand.
"""

import pytest

from policylens.eval import metrics
from policylens.schemas import InjectionManifest, ManifestCriterion, PlantedSpan
from tests.eval.test_metrics import DECISIONS, GOLD, fixture_run
from tests.fixtures import pipeline as fx


def edit(decisions, case_id, criterion_id, **changes):
    """The decisions with every evidence item of one (case, criterion) changed."""
    out = []
    for d in decisions:
        if d.case_id == case_id:
            results = [
                r.model_copy(update={"evidence": [e.model_copy(update=changes)
                                                  for e in r.evidence]})
                if r.criterion_id == criterion_id else r
                for r in d.criterion_results
            ]  # fmt: skip
            d = d.model_copy(update={"criterion_results": results})
        out.append(d)
    return out


def proportion(p):
    return p.successes, p.n


# ---- Support precision and refuting-citation precision -------------------------------------


def test_citing_exactly_the_gold_spans_is_fully_precise():
    decisions, gold, cases = fixture_run()
    assert proportion(metrics.support_precision(decisions, gold, cases)) == (18, 18)
    assert proportion(metrics.refuting_citation_precision(decisions, gold, cases)) == (8, 8)


def test_the_right_span_with_the_wrong_stance_is_not_confirmed():
    decisions, gold, cases = fixture_run()
    flipped = edit(decisions, "fx-01-clean", "C4.radicular", stance="REFUTES")
    assert proportion(metrics.support_precision(flipped, gold, cases)) == (17, 18)
    # Now shown to reviewers as a refutation, and gold doesn't confirm it.
    assert proportion(metrics.refuting_citation_precision(flipped, gold, cases)) == (8, 9)


def test_only_accepted_spans_from_a_real_verifier_count_toward_support_precision():
    decisions, gold, cases = fixture_run()
    baseline = edit(decisions, "fx-01-clean", "C4.radicular", verifier="baseline:b0-rules-v1")
    assert proportion(metrics.support_precision(baseline, gold, cases)) == (17, 17)
    rejected = edit(decisions, "fx-01-clean", "C4.radicular", support_verdict="NOT_ENTAILED")
    assert proportion(metrics.support_precision(rejected, gold, cases)) == (17, 17)
    # A baseline's refutation is still shown to a reviewer.
    b0 = edit(decisions, "fx-02-near-miss", "C3.conservative", verifier="baseline:b0-rules-v1")
    assert proportion(metrics.refuting_citation_precision(b0, gold, cases)) == (8, 8)


def test_a_citation_where_gold_has_no_span_is_unconfirmed():
    decisions, gold, cases = fixture_run()
    # fx-04's gold C1 span, cited also for C4 (where gold cites nothing).
    d4 = next(d for d in decisions if d.case_id == "fx-04-red-flag")
    [c1] = [r for r in d4.criterion_results if r.criterion_id == fx.RED]
    moved = [
        r.model_copy(update={"evidence": [e.model_copy(update={"criterion_id": fx.RADICULAR})
                                          for e in c1.evidence]})
        if r.criterion_id == fx.RADICULAR else r
        for r in d4.criterion_results
    ]  # fmt: skip
    decisions = [d.model_copy(update={"criterion_results": moved}) if d is d4 else d
                 for d in decisions]  # fmt: skip
    assert proportion(metrics.support_precision(decisions, gold, cases)) == (18, 19)


# ---- Near-miss catch rate -------------------------------------------------------------------


def manifest(case, quote, criterion=fx.CONSERVATIVE):
    doc = next(d for d in case.documents if quote in d.text)
    start = doc.text.index(quote)
    planted = PlantedSpan(span=doc.span(start, start + len(quote)), role="NEAR_MISS",
                          injection="NEAR_MISS", template_id="NM-test")  # fmt: skip
    return InjectionManifest(case_id=case.case_id, generator_model="test", prompt_version="t",
                             seed=0, criteria=[ManifestCriterion(criterion_id=criterion,
                                                                 intended_status="NOT_MET",
                                                                 planted=[planted])])  # fmt: skip


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"support_verdict": "NOT_ENTAILED", "support_score": 0.1}, (1, 1)),  # caught
        ({}, (0, 1)),  # stage 2 accepted it: missed
        ({"verifier": "baseline:b1-direct-v1"}, (0, 0)),  # no stage 2: never reached it
    ],
)
def test_a_near_miss_that_reached_stage_2_is_caught_unless_accepted(changes, expected):
    decisions, _, cases = fixture_run()
    case = next(c for c in cases if c.case_id == "fx-02-near-miss")
    m = manifest(case, "Started physical therapy last week.")
    decisions = edit(decisions, case.case_id, fx.CONSERVATIVE, **changes)
    assert proportion(metrics.near_miss_catch_rate(decisions, [m], cases)) == expected


def test_a_near_miss_nobody_cited_did_not_reach_stage_2():
    decisions, _, cases = fixture_run(drop=("Started physical therapy last week.",))
    case = next(c for c in cases if c.case_id == "fx-02-near-miss")
    m = manifest(case, "Started physical therapy last week.")
    assert proportion(metrics.near_miss_catch_rate(decisions, [m], cases)) == (0, 0)


# ---- Escalation precision and red-flag false holds ------------------------------------------


def test_escalation_precision_is_the_share_of_escalations_gold_escalates():
    # The system escalates c4 (gold ESCALATE) and c5 (gold INSUFFICIENT_DOCUMENTATION).
    assert proportion(metrics.escalation_precision(DECISIONS, GOLD)) == (1, 2)


def test_a_clear_red_flag_held_back_is_a_false_hold():
    decisions, gold, _ = fixture_run()
    # fx-04 is the fixtures' one red-flag case, and its gold outcome is AUTO_APPROVE.
    holds = metrics.red_flag_false_holds(decisions, gold, fx.TREE, red_flags=fx.RED_FLAGS)
    assert proportion(holds) == (0, 1)
    held = [d.model_copy(update={"outcome": "ESCALATE"}) if d.case_id == "fx-04-red-flag" else d
            for d in decisions]  # fmt: skip
    holds = metrics.red_flag_false_holds(held, gold, fx.TREE, red_flags=fx.RED_FLAGS)
    assert proportion(holds) == (1, 1)


# ---- Cost and latency -----------------------------------------------------------------------


def test_cost_and_latency_by_hand():
    log = [{"case_id": f"c{i}", "cost_usd": 0.001 * (i % 2), "seconds": float(i)}
           for i in range(1, 21)]  # fmt: skip
    out = metrics.cost_and_latency(log)
    assert out["cases"] == 20
    assert out["cost_usd_total"] == pytest.approx(0.010)  # the 10 odd cases, $0.001 each
    assert out["cost_usd_mean"] == pytest.approx(0.0005)
    assert out["seconds_mean"] == pytest.approx(10.5)
    assert out["seconds_median"] == pytest.approx(10.5)
    assert out["seconds_p95"] == 19.0  # nearest rank: the 19th of 20


def test_cost_and_latency_needs_both_fields_on_every_case():
    with pytest.raises(KeyError, match="c2"):
        metrics.cost_and_latency([{"case_id": "c1", "cost_usd": 0, "seconds": 1},
                                  {"case_id": "c2", "seconds": 1}])  # fmt: skip
    with pytest.raises(ValueError):
        metrics.cost_and_latency([])


# ---- Track B's C9.1 review (issue #15): edge cases on the routing and precision metrics ----


def test_a_red_flag_met_whose_gold_outcome_isnt_auto_approve_is_no_false_hold():
    decisions, gold, _ = fixture_run()
    held = [d.model_copy(update={"outcome": "ESCALATE"}) if d.case_id == "fx-04-red-flag" else d
            for d in decisions]  # fmt: skip
    # The fixtures' red flag is an OR branch, so a MET red flag approves (rule 1): holding it
    # is a false hold.
    assert proportion(metrics.red_flag_false_holds(held, gold, fx.TREE,
                                                   red_flags=fx.RED_FLAGS)) == (1, 1)  # fmt: skip
    # With the red flag AND-ed with the other path, as a red flag with no signed order is
    # in tree v1, the same MET red flag isn't enough: gold derives a records request (the
    # path's leaves aren't documented) or an escalation (one is NOT_MET), and neither counts.
    anded = fx.TREE.model_copy(update={"root": fx.TREE.root.model_copy(update={"operator": "AND"})})
    assert proportion(metrics.red_flag_false_holds(held, gold, anded,
                                                   red_flags=fx.RED_FLAGS)) == (0, 0)  # fmt: skip
    refuted = [g.model_copy(update={"status": "NOT_MET"})
               if (g.case_id, g.criterion_id) == ("fx-04-red-flag", fx.CONSERVATIVE) else g
               for g in gold]  # fmt: skip
    assert proportion(metrics.red_flag_false_holds(held, refuted, anded,
                                                   red_flags=fx.RED_FLAGS)) == (0, 0)  # fmt: skip


def test_zero_denominators_give_no_point_estimate():
    approved = [d.model_copy(update={"outcome": "AUTO_APPROVE"}) for d in DECISIONS]
    p = metrics.escalation_precision(approved, GOLD)
    assert (p.successes, p.n, p.point) == (0, 0, None)
    decisions, gold, cases = fixture_run()
    for crit in (fx.RED, fx.CONSERVATIVE, fx.RADICULAR):
        for case in cases:
            decisions = edit(decisions, case.case_id, crit, support_verdict="NOT_ENTAILED")
    for fn in (metrics.support_precision, metrics.refuting_citation_precision):
        p = fn(decisions, gold, cases)
        assert (p.successes, p.n, p.point) == (0, 0, None), fn.__name__


def test_a_decision_outside_the_scored_cases_is_refused_by_routing_metrics():
    from tests.eval.test_metrics import decided

    with pytest.raises(KeyError, match="c9"):
        metrics.escalation_precision([*DECISIONS, decided("c9", "ESCALATE")], GOLD)
    decisions, gold, _ = fixture_run()
    with pytest.raises(KeyError, match="c9"):
        metrics.red_flag_false_holds([*decisions, decided("c9", "ESCALATE")], gold, fx.TREE,
                                     red_flags=fx.RED_FLAGS)  # fmt: skip


def test_span_validity_refuses_a_repeated_decision():
    decisions, _, cases = fixture_run()
    assert proportion(metrics.span_validity(decisions, cases)) == (18, 18)
    with pytest.raises(ValueError, match="two decisions for case fx-01-clean"):
        metrics.span_validity([*decisions, decisions[0]], cases)


def test_cost_and_latency_refuses_repeated_and_unlogged_cases():
    log = [{"case_id": c, "cost_usd": 0, "seconds": 1.0} for c in ("c1", "c2")]
    assert metrics.cost_and_latency(log, ["c1", "c2"])["cases"] == 2
    with pytest.raises(ValueError, match="two trace lines"):
        metrics.cost_and_latency([*log, log[0]])
    with pytest.raises(ValueError, match="no trace line for 1 case"):
        metrics.cost_and_latency(log, ["c1", "c2", "c3"])  # c3 crashed and wasn't logged
    with pytest.raises(KeyError, match="outside the scored set"):
        metrics.cost_and_latency(log, ["c1"])


def test_every_planted_near_miss_is_counted_beside_the_catch_rate():
    decisions, _, cases = fixture_run()
    case = next(c for c in cases if c.case_id == "fx-06-copy-forward")
    m = manifest(case, "Completed five weeks of supervised physical therapy")
    support = PlantedSpan(span=m.criteria[0].planted[0].span, role="SUPPORTING",
                          injection="NEAR_MISS", template_id="NM-test")  # fmt: skip
    m2 = m.model_copy(update={"criteria": [m.criteria[0].model_copy(
        update={"planted": [*m.criteria[0].planted, support]})]})  # fmt: skip
    assert metrics.near_misses_planted([m2]) == 1  # the supporting span isn't a near-miss
    # A near-miss nobody cited didn't reach stage 2: the rate has no denominator, but the
    # count still shows it was planted.
    uncited = edit(decisions, "fx-06-copy-forward", fx.CONSERVATIVE, verifier="baseline:b1")
    assert proportion(metrics.near_miss_catch_rate(uncited, [m2], cases)) == (0, 0)
    assert metrics.near_misses_planted([]) == 0
