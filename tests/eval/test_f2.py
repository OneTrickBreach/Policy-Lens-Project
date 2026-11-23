"""Card F2's comparison measures (eval/f2.py): calibration, McNemar's exact test, the seed
spread and the rule (field 10), on made-up numbers."""

import math

import pytest

from policylens.eval import f2


def test_platt_scaling_fixes_a_score_that_is_too_confident():
    # A score of 0.9 that is right 60% of the time, and 0.1 that is right 40% of the time
    scores = [0.9] * 10 + [0.1] * 10
    labels = [True] * 6 + [False] * 4 + [True] * 4 + [False] * 6
    ab = f2.platt_fit(scores, labels)
    hi, lo = f2.platt_apply(ab, [0.9, 0.1])
    assert hi == pytest.approx(0.6, abs=0.03) and lo == pytest.approx(0.4, abs=0.03)
    calibrated = f2.platt_apply(ab, scores)
    assert f2.ece(calibrated, labels, groups=scores) < 0.05 < f2.ece(scores, labels, groups=scores)


def test_platt_scaling_on_separable_data_stays_finite_and_needs_both_labels():
    a, b = f2.platt_fit([0.0, 0.0, 1.0, 1.0], [False, False, True, True])
    assert math.isfinite(a) and math.isfinite(b) and a > 0
    with pytest.raises(ValueError, match="both labels"):
        f2.platt_fit([0.2, 0.8], [True, True])


def test_ece_and_brier():
    assert f2.ece([1.0, 0.0], [True, False]) == 0.0
    assert f2.brier([1.0, 0.0], [True, False]) == 0.0
    assert f2.brier([0.5, 0.5], [True, False]) == 0.25
    # one bin per raw value: 1/3 of the pairs scored 2/3 are true, so that bin is off by 1/3
    probs, labels = [2 / 3] * 3 + [0.0] * 3, [True, False, False] + [False] * 3
    assert f2.ece(probs, labels, groups=probs) == pytest.approx(0.5 * (1 / 3))


def test_mcnemar_exact_matches_the_cards_worked_counts():
    # Field 10 (b): with about 40 pairs, 6 discordant pairs all one way is a win
    a = [True] * 6 + [False] * 34
    b = [False] * 40
    t = f2.mcnemar(a, b)
    assert (t["only_a"], t["only_b"]) == (6, 0) and t["p"] == pytest.approx(2 / 64)
    assert f2.beats(a, b) and not f2.beats(b, a)
    five = [True] * 5 + [False] * 35
    assert not f2.beats(five, b)  # 5 to 0: p = 0.0625
    assert f2.mcnemar(b, b)["p"] == 1.0
    with pytest.raises(ValueError):
        f2.mcnemar(a, b[:-1])


def test_spread_and_median_seed():
    assert f2.spread([0.5]) == {"mean": 0.5, "sd": 0.0, "seeds": 1}
    s = f2.spread([0.1, 0.2, 0.3])
    assert s["mean"] == pytest.approx(0.2) and s["sd"] == pytest.approx(0.1) and s["seeds"] == 3
    assert f2.median_seed({"s1": 0.9, "s2": 0.5, "s3": 0.7}) == "s3"


def _caught(n):
    return [True] * n + [False] * (40 - n)


def test_the_rule_keeps_the_earliest_eligible_row_without_a_significant_gain():
    rule = f2.apply_rule({"baseline": False, "classical": True, "deep": True, "foundation": True},
                         {"baseline": _caught(10), "classical": _caught(20),
                          "deep": _caught(24), "foundation": _caught(25)})  # fmt: skip
    assert rule["chosen"] == "classical" and not rule["advisory"]


def test_a_later_row_wins_only_by_beating_every_earlier_eligible_row():
    caught = {"baseline": _caught(10), "classical": _caught(12), "deep": _caught(30),
              "foundation": _caught(31)}  # fmt: skip
    rule = f2.apply_rule({"baseline": True, "classical": True, "deep": True, "foundation": True},
                         caught)  # fmt: skip
    assert rule["chosen"] == "deep"  # foundation doesn't beat deep, so it can't be chosen


def test_foundation_must_beat_all_three_others_on_the_slice():
    caught = {"baseline": _caught(30), "classical": _caught(5), "deep": _caught(5),
              "foundation": _caught(31)}  # fmt: skip
    rule = f2.apply_rule({"baseline": False, "classical": True, "deep": False, "foundation": True},
                         caught)  # fmt: skip
    # foundation beats classical (the earlier eligible row), but not the ineligible baseline
    assert rule["chosen"] == "classical"
    assert any("field 10 c" in s for s in rule["steps"])


def test_no_eligible_row_leaves_stage_2_advisory_with_the_best_catcher_as_veto():
    caught = {"baseline": _caught(10), "classical": _caught(20), "deep": _caught(20),
              "foundation": _caught(15)}  # fmt: skip
    rule = f2.apply_rule(dict.fromkeys(caught, False), caught)
    assert rule == {**rule, "chosen": None, "advisory": True, "veto": "classical"}


def test_eligibility_checks_all_four_conditions():
    assert f2.eligible(0.96, 0.05, 0.85, 0.05)["eligible"]
    out = f2.eligible(0.90, 0.12, 0.70, 0.20)
    assert not out["eligible"] and not any(out["checks"].values())


def _f2_compare():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "scripts" / "f2_compare.py"
    spec = importlib.util.spec_from_file_location("f2_compare", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_judges_runs_draw_their_own_samples_and_run_0_is_the_frozen_rows_draw():
    from policylens.verify import judge, support
    from tests.fixtures import pipeline as fx
    from tests.verify.test_judge import FakeClient, case, three

    c = case("fx-03-negated-red-flag")
    ev = three(c)[:2]  # the stage-1-verified pairs
    script = _f2_compare()
    clients = [FakeClient() for _ in range(3)]
    outs = [script.judge_case(ev, fx.TREE, c, judge.DEFAULT, r, "tree", client=clients[r])[0]
            for r in range(3)]  # fmt: skip
    frozen = judge.verify_support_judge(ev, fx.TREE, c, client=FakeClient(),
                                        neighbors=support.F2_NEIGHBORS).evidence  # fmt: skip
    got = [(e.support_verdict, e.support_score, e.verifier) for e in outs[0]]
    assert got == [(e.support_verdict, e.support_score, e.verifier) for e in frozen]
    draws = [[(k["sample_index"], k["seed"], k["temperature"]) for k in cl.calls] for cl in clients]
    assert draws[0] == [(0, None, None), (1, 1, 0.7), (2, 2, 0.7)]
    assert draws[2] == [(6, None, None), (7, 7, 0.7), (8, 8, 0.7)]
