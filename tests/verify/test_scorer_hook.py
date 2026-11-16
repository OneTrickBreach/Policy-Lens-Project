"""Card F2's other rows as stage-2 scorers: loaded by import path, checked on every call."""

import hashlib
import sys
import types

import pytest

from policylens.decide.thresholds import OPERATING_POINTS
from policylens.eval import stage2
from policylens.verify.nli import LABELS, CheckedScorer, load_scorer
from tests.fixtures import pipeline as fx
from tests.test_pipeline import GoldNLI


class Fixed:
    """Returns `rows` (or one fixed row per pair)."""

    def __init__(self, row=None, rows=None, name="classical-f2-test"):
        self.row, self.rows, self.name = row, rows, name

    def probs(self, pairs):
        return self.rows if self.rows is not None else [dict(self.row) for _ in pairs]


GOOD = {"entailment": 0.7, "neutral": 0.2, "contradiction": 0.1}


def test_good_probabilities_pass_as_floats():
    import numpy as np

    scorer = CheckedScorer(Fixed({k: np.float64(v) for k, v in GOOD.items()}))
    out = scorer.probs([("premise", "claim")] * 2)
    assert out == [GOOD, GOOD] and all(type(v) is float for v in out[0].values())
    assert scorer.name == "classical-f2-test"


@pytest.mark.parametrize("bad", [
    {"entailment": 0.7, "neutral": 0.3},  # a label missing
    {**GOOD, "other": 0.0},  # an extra label
    {"entailment": 0.7, "neutral": 0.2, "contradiction": 0.2},  # sums to 1.1
    {"entailment": 1.2, "neutral": -0.1, "contradiction": -0.1},  # sums to 1, out of range
])  # fmt: skip
def test_rows_that_are_not_three_probabilities_are_refused(bad):
    with pytest.raises(ValueError):
        CheckedScorer(Fixed(bad)).probs([("premise", "claim")])


def test_one_row_per_pair():
    with pytest.raises(ValueError, match="1 rows for 2 pairs"):
        CheckedScorer(Fixed(rows=[GOOD])).probs([("a", "b"), ("c", "d")])


@pytest.mark.parametrize("name", ["", "two words", None])
def test_a_scorer_needs_a_name(name):
    with pytest.raises(ValueError, match="needs a name"):
        CheckedScorer(Fixed(GOOD, name=name))


def test_a_scorer_without_probs_is_refused():
    with pytest.raises(ValueError, match="no probs"):
        CheckedScorer(types.SimpleNamespace(name="classical-f2"))


@pytest.fixture
def row(monkeypatch, tmp_path):
    """A scorer factory inside policylens, and its weights file."""
    module = types.ModuleType("policylens._fake_scorer_row")
    module.make = lambda path, name="classical-f2-v1": Fixed(GOOD, name=name)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    weights = tmp_path / "weights.json"
    weights.write_text("{}", encoding="utf-8")
    return module, weights


def test_load_scorer_names_the_scorer_by_its_weights_and_needs_the_file(row):
    module, weights = row
    scorer = load_scorer(f"{module.__name__}:make", weights)
    tag = hashlib.sha256(b"{}").hexdigest()[:12]
    assert isinstance(scorer, CheckedScorer) and scorer.name == f"classical-f2-v1@{tag}"
    assert scorer.probs([("p", "h")]) == [GOOD]
    with pytest.raises(ValueError, match="--scorer-arg"):
        load_scorer(f"{module.__name__}:make", None)
    with pytest.raises(ValueError, match="inside policylens"):
        load_scorer("tests.verify.test_scorer_hook:Fixed", weights)


@pytest.mark.parametrize("own", [next(iter(OPERATING_POINTS)), "MoritzLaurer/nli@abc",
                                 "gold-nli@0", "f2-classical"])  # fmt: skip
def test_another_rows_scorer_cant_pass_for_the_pinned_model_or_a_c10_3_checkpoint(row, own):
    module, weights = row
    module.make = lambda path: Fixed(GOOD, name=own)
    with pytest.raises(ValueError, match="named classical"):
        load_scorer(f"{module.__name__}:make", weights)


def test_a_classical_scorer_with_a_recorded_operating_point_still_loads(row, monkeypatch):
    # Track B's review (Nov 15): recording F2/classical's point must not lock it out.
    from policylens.decide import thresholds

    module, weights = row
    name = load_scorer(f"{module.__name__}:make", weights).name
    monkeypatch.setitem(thresholds.OPERATING_POINTS, name, 0.5)
    assert load_scorer(f"{module.__name__}:make", weights).name == name
    assert thresholds.threshold_for(name) == 0.5


def test_a_checked_scorer_runs_through_stage_2_like_the_nli_model():
    # C9.3's measurement takes any scorer: the same verdicts through the check as without it.
    labels = [g for g in fx.gold() if g.evidence]
    plain = stage2.judged(fx.TREE, fx.cases(), labels, GoldNLI())
    checked = stage2.judged(fx.TREE, fx.cases(), labels, CheckedScorer(GoldNLI()))
    assert plain == checked and plain
    assert set(LABELS) == {"entailment", "neutral", "contradiction"}
