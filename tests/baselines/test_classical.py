"""Card F3's classical hook: another row's model, read through stage 1 and the shared tree walk."""

import sys
import types
from datetime import UTC, datetime

import pytest

from policylens.baselines import classical, is_baseline
from policylens.baselines.classical import Chart, Reading
from policylens.eval.derive import derive_outcomes
from tests.fixtures import pipeline as fx

WHEN = datetime(2026, 11, 15, tzinfo=UTC)


class GoldClassical:
    """Reads exactly the gold spans of the case it's shown, and accepts every one: what a
    perfect classical model would say. It records what it was given."""

    name = "classical-gold"

    def __init__(self, accept=True, extra=None):
        self.accept, self.extra, self.charts = accept, extra or {}, []

    def read(self, chart, tree):
        self.charts.append(chart)
        out = {}
        for g in fx.gold():
            if g.case_id == chart.case_id:
                out[g.criterion_id] = [Reading(e.span, e.stance, self.accept, 0.9)
                                       for e in g.evidence]  # fmt: skip
        for leaf_id, readings in self.extra.items():
            out[leaf_id] = readings
        return out


def decide(case, model, threshold=0.0):
    # Threshold 0: the would-be outcome. Rule 5 at a recorded point has its own tests below.
    return classical.decide_case(case, fx.TREE, model, red_flags=fx.RED_FLAGS, commit="abc1234",
                                 created_at=WHEN, threshold=threshold)  # fmt: skip


def first_label():
    """A fixture case and one of its gold labels that cites a span."""
    g = next(g for g in fx.gold() if g.evidence)
    return next(c for c in fx.cases() if c.case_id == g.case_id), g


def test_a_perfect_classical_model_reaches_every_gold_outcome():
    expected = derive_outcomes(fx.TREE, fx.gold(), red_flags=fx.RED_FLAGS)
    for case in fx.cases():
        d = decide(case, GoldClassical())
        assert d.outcome == expected[case.case_id], case.case_id
        assert d.provenance.models == {"classical": "baseline:classical-gold"}
        for e in (e for r in d.criterion_results for e in r.evidence):
            assert e.span_verified and e.support_verdict == "ENTAILED"
            assert is_baseline(e.verifier)  # stage-2 metrics leave its verdicts out (D-025)


def test_the_model_sees_the_chart_and_never_the_pool_or_generator():
    model = GoldClassical()
    case = fx.cases()[0]
    decide(case.model_copy(update={"pool": "adversarial"}), model)
    (chart,) = model.charts
    assert isinstance(chart, Chart) and chart.case_id == case.case_id
    assert chart.documents == tuple(case.documents) and chart.requested_on == case.requested_on
    assert not hasattr(chart, "pool") and not hasattr(chart, "generator")


def test_a_span_below_the_margin_makes_the_leaf_need_judgment_not_undocumented():
    case, g = first_label()
    d = decide(case, GoldClassical(accept=False))
    result = next(r for r in d.criterion_results if r.criterion_id == g.criterion_id)
    assert result.status == "NEEDS_JUDGMENT"  # the chart says something there (D-054)
    assert {e.support_verdict for e in result.evidence} == {"NOT_ENTAILED"}
    assert d.outcome != "AUTO_APPROVE"


def test_a_span_that_fails_stage_1_is_unchecked_and_says_nothing():
    case, g = first_label()
    e = g.evidence[0]
    wrong = e.span.model_copy(update={"start_char": e.span.start_char + 1,
                                      "end_char": e.span.end_char + 1})  # fmt: skip
    model = GoldClassical(extra={g.criterion_id: [Reading(wrong, e.stance, True, 0.99)]})
    result = next(r for r in decide(case, model).criterion_results
                  if r.criterion_id == g.criterion_id)  # fmt: skip
    (ev,) = result.evidence
    assert not ev.span_verified and ev.support_verdict == "UNCHECKED" and ev.verifier is None
    assert result.status == "NOT_DOCUMENTED"


def test_a_leaf_with_no_readings_is_not_documented():
    case, g = first_label()
    result = next(r for r in decide(case, GoldClassical(extra={g.criterion_id: []}))
                  .criterion_results if r.criterion_id == g.criterion_id)  # fmt: skip
    assert result.status == "NOT_DOCUMENTED" and result.evidence == []


def test_readings_outside_the_tree_or_out_of_range_are_refused():
    case, g = first_label()
    with pytest.raises(ValueError, match="not in tree"):
        decide(case, GoldClassical(extra={"C99.made_up": []}))
    e = g.evidence[0]
    with pytest.raises(ValueError, match="outside"):
        decide(case, GoldClassical(extra={g.criterion_id: [Reading(e.span, e.stance, True, 1.5)]}))
    with pytest.raises(ValueError, match="stance"):
        decide(case, GoldClassical(extra={g.criterion_id: [Reading(e.span, "MAYBE", True, 0.5)]}))


@pytest.mark.parametrize("name", ["b0-rules-v1", "Classical", "classical f3", "", None])
def test_a_model_is_named_classical_so_its_verifier_id_is_its_own(name):
    model = types.SimpleNamespace(name=name, read=lambda chart, tree: {})
    with pytest.raises(ValueError, match="named classical"):
        classical.check_model(model)


def test_load_names_the_model_by_its_weights_and_needs_the_file(monkeypatch, tmp_path):
    import hashlib

    weights = tmp_path / "weights.json"
    weights.write_text("{}", encoding="utf-8")
    module = types.ModuleType("policylens._fake_classical_row")
    module.make = lambda path: types.SimpleNamespace(name=f"classical-{path.stem}",
                                                     read=lambda chart, tree: {})  # fmt: skip
    monkeypatch.setitem(sys.modules, module.__name__, module)
    model = classical.load(f"{module.__name__}:make", weights)
    tag = hashlib.sha256(b"{}").hexdigest()[:12]
    assert model.name == f"classical-weights@{tag}"
    assert classical.verifier_of(model) == f"baseline:classical-weights@{tag}"
    with pytest.raises(ValueError, match="--classical-arg"):
        classical.load(f"{module.__name__}:make", None)


def test_confidence_is_the_lowest_predicted_probability_on_the_approval_path():
    # Card F3: the classical row's confidence. Every leaf on the path gets 0.9 except one.
    approve = next(c for c in fx.cases()
                   if decide(c, GoldClassical()).outcome == "AUTO_APPROVE")  # fmt: skip
    d = decide(approve, GoldClassical())
    assert d.confidence == 0.9 and d.confidence_components.min_support_score == 0.9
    met = next(r for r in d.criterion_results if r.status == "MET")
    lower = [Reading(e.span, e.stance, True, 0.6) for e in met.evidence]
    d = decide(approve, GoldClassical(extra={met.criterion_id: lower}))
    assert d.confidence == 0.6
    assert d.provenance.prompt_versions["confidence"] == classical.CONFIDENCE_VERSION


def test_no_approval_path_means_no_confidence():
    for case in fx.cases():
        d = decide(case, GoldClassical(accept=False))  # nothing accepted: no leaf is MET
        assert d.confidence == 0.0 and d.outcome != "AUTO_APPROVE"


def test_rule_5_at_the_models_recorded_threshold(monkeypatch):
    from policylens.decide import thresholds

    approve = next(c for c in fx.cases()
                   if decide(c, GoldClassical()).outcome == "AUTO_APPROVE")  # fmt: skip
    model, verifier = GoldClassical(), "baseline:classical-gold"
    # None recorded: nothing approves, as for any verifier before its curve is drawn (D-055)
    assert decide(approve, model, threshold=None).outcome == "ESCALATE"
    monkeypatch.setitem(thresholds.OPERATING_POINTS, verifier, 0.85)
    assert decide(approve, model, threshold=None).outcome == "AUTO_APPROVE"  # 0.9 >= 0.85
    monkeypatch.setitem(thresholds.OPERATING_POINTS, verifier, 0.95)
    d = decide(approve, model, threshold=None)
    assert d.outcome == "ESCALATE" and d.provenance.prompt_versions["threshold"] == "recorded"


def test_the_curve_points_are_would_be_outcomes_with_the_classical_confidence():
    # scripts/risk_coverage.py --classical draws the row's curve from these.
    import importlib.util
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    script = root / "scripts" / "risk_coverage.py"
    spec = importlib.util.spec_from_file_location("risk_coverage", script)
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    gold = derive_outcomes(fx.TREE, fx.gold(), red_flags=fx.RED_FLAGS)
    points = rc.classical_points(GoldClassical(), fx.TREE, fx.cases(), fx.RED_FLAGS, gold,
                                 "gold", "abc1234")  # fmt: skip
    assert len(points) == len(fx.cases())
    for q in points:  # a perfect model would approve exactly gold's approvals, at 0.9
        assert q.would_approve == (q.gold == "AUTO_APPROVE")
        if q.would_approve:
            assert q.confidence == 0.9
    assert any(q.would_approve for q in points)
