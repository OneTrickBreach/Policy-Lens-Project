"""F3/classical (card F3's classical row) on the pipeline fixture only: never real case text."""

import json

import pytest

from policylens.baselines import classical as hook
from policylens.classical import f3
from policylens.eval.derive import derive_outcomes, gold_statuses
from tests.fixtures import pipeline as fx

CONS, RAD, RED = fx.CONSERVATIVE, fx.RADICULAR, fx.RED


def _silver():
    return [x.model_copy(update={"annotator": "silver:notes-v6"}) for x in fx.gold()]


@pytest.fixture(scope="module", autouse=True)
def few_steps():
    # The row fits with 32,000 steps; the fixture's behaviour doesn't depend on it, CI time does.
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(f3, "ITERATIONS", 500)
        yield


@pytest.fixture(scope="module")
def trained(few_steps):
    cases = fx.cases()
    obj, record = f3.trials(cases, cases, _silver(), fx.TREE, seeds=(1, 2),
                            red_flags=fx.RED_FLAGS)  # fmt: skip
    return obj, record


def test_macro_f1_by_hand():
    # MET: tp 1, fp 0, fn 1 -> 2/3; NOT_MET: tp 1, fp 1, fn 0 -> 2/3
    assert f3.macro_f1(["MET", "MET", "NOT_MET"], ["MET", "NOT_MET", "NOT_MET"]) == (
        pytest.approx(2 / 3)
    )
    assert f3.macro_f1([], []) == 0.0


def test_passages_are_the_charts_own_text_with_offsets():
    case = fx.cases()[0]
    leaf = next(lf for lf in fx.TREE.leaves() if lf.id == CONS)
    hits = f3.passages(case.documents, leaf, 3)
    assert 0 < len(hits) <= 3
    for doc, chunk in hits:
        assert doc.text[chunk.start : chunk.end] == chunk.text


def test_record_flags_count_resource_kinds_and_therapy():
    flags = f3.record_flags(fx.cases()[0].documents)  # notes only: nothing structured
    assert set(flags) == {f"record:{t}" for t in f3.RECORD_TYPES} | {
        "record:therapy",
        "record:imaging_order",
    }
    assert all(v == 0 for v in flags.values())


def _model_with(preds, margin=0.2, red_flags=()):
    m = f3.Model({"version": f3.F3_VERSION, "settings": {"k": 3}, "margin": margin,
                  "red_flags": list(red_flags), "leaves": {}})  # fmt: skip
    m.predictions = lambda chart, tree: preds
    return m


def _pred(probs):
    span = fx.cases()[0].documents[0].span(0, 3)
    return f3.Prediction(dict(zip(f3.STATUSES, probs, strict=True)),
                         {s: span for s in f3.STATUSES})  # fmt: skip


def test_read_accepts_every_documented_status_and_the_margin_marks_only_red_flags():
    preds = {
        "sure-met": _pred((0.8, 0.1, 0.1)),
        "sure-not-met": _pred((0.1, 0.8, 0.1)),
        "sure-nd": _pred((0.1, 0.1, 0.8)),
        "close-nd": _pred((0.1, 0.4, 0.5)),
        "close-met": _pred((0.45, 0.1, 0.45 - 1e-6)),
        "nothing": None,
    }  # fmt: skip
    chart = hook.chart_of(fx.cases()[0])
    # Off the red flags the margin does nothing: the likeliest status is the reading.
    r = _model_with(preds).read(chart, fx.TREE)
    assert set(r) == {"sure-met", "sure-not-met", "close-met"}
    assert [(x.stance, x.accepted) for x in r["sure-met"]] == [("SUPPORTS", True)]
    assert [(x.stance, x.accepted) for x in r["sure-not-met"]] == [("REFUTES", True)]
    assert [(x.stance, x.accepted) for x in r["close-met"]] == [("SUPPORTS", True)]
    assert r["sure-met"][0].score == pytest.approx(0.8)
    # On a red flag, two statuses closer than the margin: a reading the model doesn't accept.
    # An uncertain "not documented" red flag is never silence (D-021).
    r = _model_with(preds, red_flags=preds).read(chart, fx.TREE)
    assert set(r) == {"sure-met", "sure-not-met", "close-nd", "close-met"}
    assert [(x.stance, x.accepted) for x in r["sure-met"]] == [("SUPPORTS", True)]
    assert [(x.stance, x.accepted) for x in r["close-nd"]] == [("REFUTES", False)]
    assert [(x.stance, x.accepted) for x in r["close-met"]] == [("SUPPORTS", False)]


def test_a_red_flag_whose_gap_equals_the_margin_is_uncertain():
    # Track C, Nov 17: uncertain at a gap at most the margin, so the margin is an observed gap.
    nd = _pred((0.1, 0.3, 0.6))
    preds = {"rf": nd}
    chart = hook.chart_of(fx.cases()[0])
    r = _model_with(preds, margin=nd.margin, red_flags=preds).read(chart, fx.TREE)
    assert [(x.stance, x.accepted) for x in r["rf"]] == [("REFUTES", False)]
    assert _model_with(preds, margin=nd.margin - 1e-9, red_flags=preds).read(chart, fx.TREE) == {}


def test_a_model_without_its_margin_reads_nothing():
    with pytest.raises(ValueError, match="no margin yet"):
        _model_with({}, margin=None).read(hook.chart_of(fx.cases()[0]), fx.TREE)


def test_the_trials_run_the_grid_and_select(trained):
    obj, record = trained
    assert len(record["runs"]) == 12 * 2
    assert {r["point"] for r in record["runs"]} == {
        f3.point_name(c, w, k) for c in f3.CS for w in f3.CLASS_WEIGHTS for k in f3.KS
    }
    assert obj["point"] == record["selection"]["point"] and obj["margin"] is None
    assert set(obj["leaves"]) == {CONS, RAD, RED}  # every automatable leaf
    assert obj["red_flags"] == sorted(fx.RED_FLAGS)


def test_ties_go_to_the_smaller_k_then_no_weighting_then_the_smaller_c():
    cfgs = [{"C": c, "class_weight": w, "k": k} for c in f3.CS for w in f3.CLASS_WEIGHTS
            for k in f3.KS]  # fmt: skip
    first = min(cfgs, key=f3.simpler)
    assert first == {"C": 0.1, "class_weight": None, "k": 3}
    assert f3.simpler({"C": 10.0, "class_weight": None, "k": 3}) < f3.simpler(
        {"C": 0.1, "class_weight": "balanced", "k": 3})  # fmt: skip


def test_the_hook_names_the_model_by_its_file_and_the_margin_follows_its_rule(trained,
                                                                          tmp_path):  # fmt: skip
    obj, _ = trained
    path = tmp_path / "m.json"
    path.write_text(json.dumps(obj))
    named = hook.load("policylens.classical.f3:model", path)
    assert named.name.startswith("classical-f3-v1@") and len(named.name) == len(
        "classical-f3-v1@") + 12  # fmt: skip
    with pytest.raises(ValueError, match="--classical-arg"):
        hook.load("policylens.classical.f3:model", None)
    m = named.model
    cases = fx.cases()
    labels = fx.gold()
    pools = {"gold": (cases, gold_statuses(fx.TREE, labels),
                      derive_outcomes(fx.TREE, labels, red_flags=fx.RED_FLAGS))}  # fmt: skip
    margin, curve = f3.choose_margin(m, pools, fx.TREE, fx.RED_FLAGS)
    assert curve[-1]["margin"] == margin and curve[-1]["misroutes"] == {"gold": []}
    assert all(p["misroutes"]["gold"] for p in curve[:-1])  # the smallest such margin
    gaps = {pred.margin for c in cases for cid, pred in m.predictions(hook.chart_of(c),
            fx.TREE).items() if pred is not None and cid in m.red_flags}  # fmt: skip
    assert margin in gaps | {0.0, 1.0}  # an observed gap, never a nudged one
    margins = [p["margin"] for p in curve]
    assert margins == sorted(margins)
    m.margin = margin
    d = hook.decide_case(cases[0], fx.TREE, named, red_flags=fx.RED_FLAGS, commit="0000000")
    assert d.provenance.models == {"classical": f"baseline:{named.name}"}
    assert all(e.span_verified for r in d.criterion_results for e in r.evidence)
    # No threshold recorded for these weights: nothing approves (D-055).
    assert d.outcome != "AUTO_APPROVE"


def test_the_model_file_round_trips_and_is_deterministic(trained):
    cases = fx.cases()
    again, _ = f3.trials(cases, cases, _silver(), fx.TREE, seeds=(1, 2),
                         red_flags=fx.RED_FLAGS)  # fmt: skip
    assert json.dumps(again, sort_keys=True) == json.dumps(trained[0], sort_keys=True)


def test_a_wrong_model_file_is_refused(tmp_path):
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"version": "other"}))
    with pytest.raises(ValueError, match="not classical-f3-v1"):
        f3.model(path)
