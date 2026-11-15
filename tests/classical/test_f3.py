"""F3/classical (card F3's classical row) on the pipeline fixture only: never real case text."""

import json

import pytest

from policylens.baselines import classical as hook
from policylens.classical import f3
from policylens.eval.derive import derive_outcomes
from tests.fixtures import pipeline as fx

CONS, RAD, RED = fx.CONSERVATIVE, fx.RADICULAR, fx.RED


def _silver():
    return [x.model_copy(update={"annotator": "silver:notes-v6"}) for x in fx.gold()]


@pytest.fixture(scope="module")
def trained():
    cases = fx.cases()
    obj, record = f3.trials(cases, cases, _silver(), fx.TREE, seeds=(1, 2))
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


def _model_with(preds, margin=0.2):
    m = f3.Model({"version": f3.F3_VERSION, "settings": {"k": 3}, "margin": margin,
                  "leaves": {}})  # fmt: skip
    m.predictions = lambda chart, tree: preds
    return m


def _pred(probs):
    span = fx.cases()[0].documents[0].span(0, 3)
    return f3.Prediction(dict(zip(f3.STATUSES, probs, strict=True)),
                         {s: span for s in f3.STATUSES})  # fmt: skip


def test_read_follows_the_margin_rule():
    m = _model_with({
        "sure-met": _pred((0.8, 0.1, 0.1)),
        "sure-not-met": _pred((0.1, 0.8, 0.1)),
        "sure-nd": _pred((0.1, 0.1, 0.8)),
        "unsure-nd": _pred((0.1, 0.4, 0.5)),
        "unsure-met": _pred((0.45, 0.1, 0.45 - 1e-6)),
        "nothing": None,
    })  # fmt: skip
    r = m.read(hook.chart_of(fx.cases()[0]), fx.TREE)
    assert set(r) == {"sure-met", "sure-not-met", "unsure-nd", "unsure-met"}
    assert [(x.stance, x.accepted) for x in r["sure-met"]] == [("SUPPORTS", True)]
    assert [(x.stance, x.accepted) for x in r["sure-not-met"]] == [("REFUTES", True)]
    # an uncertain "not documented" is never silence: a reading the model doesn't accept
    assert [(x.stance, x.accepted) for x in r["unsure-nd"]] == [("REFUTES", False)]
    assert [(x.stance, x.accepted) for x in r["unsure-met"]] == [("SUPPORTS", False)]
    assert r["sure-met"][0].score == pytest.approx(0.8)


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


def test_the_hook_runs_the_model_and_the_margin_removes_false_approvals(trained, tmp_path):
    obj, _ = trained
    path = tmp_path / "m.json"
    path.write_text(json.dumps(obj))
    m = hook.load("policylens.classical.f3:model", path)
    assert m.name == "classical-f3-v1"
    cases = fx.cases()
    out = derive_outcomes(fx.TREE, fx.gold(), red_flags=fx.RED_FLAGS)
    margin, curve = f3.choose_margin(m, {"gold": (cases, out)}, fx.TREE, fx.RED_FLAGS)
    assert curve[-1]["margin"] == margin and curve[-1]["false_approvals"] == {"gold": []}
    assert all(p["false_approvals"]["gold"] for p in curve[:-1])  # the smallest such margin
    margins = [p["margin"] for p in curve]
    assert margins == sorted(margins)
    m.margin = margin
    d = hook.decide_case(cases[0], fx.TREE, m, red_flags=fx.RED_FLAGS, commit="0000000")
    assert d.provenance.models == {"classical": "baseline:classical-f3-v1"}
    assert all(e.span_verified for r in d.criterion_results for e in r.evidence)


def test_the_model_file_round_trips_and_is_deterministic(trained):
    cases = fx.cases()
    again, _ = f3.trials(cases, cases, _silver(), fx.TREE, seeds=(1, 2))
    assert json.dumps(again, sort_keys=True) == json.dumps(trained[0], sort_keys=True)


def test_a_wrong_model_file_is_refused(tmp_path):
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"version": "other"}))
    with pytest.raises(ValueError, match="not classical-f3-v1"):
        f3.model(path)
