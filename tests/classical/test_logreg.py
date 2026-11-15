"""The numpy logistic regression (classical rows, shared): cases checkable by hand."""

import json
import math

import numpy as np
import pytest

from policylens.classical import logreg


def test_two_points_match_the_hand_solution():
    # x = +1 is "a", x = -1 is "b". By symmetry the intercepts are 0 and w_a = -w_b = w, so
    # the objective is log(1 + e^(-2w)) + lam·w², lam = 1/(C·n). With C = 0.5 and n = 2,
    # lam = 1 and the optimum solves w = sigmoid(-2w): w ≈ 0.337 (0.34 → 0.336, 0.33 → 0.341).
    m = logreg.fit(np.array([[1.0], [-1.0]]), ["a", "b"], c=0.5)
    w = m.coef[0, 0]
    assert w == pytest.approx(1 / (1 + math.exp(2 * w)), abs=1e-6)
    assert 0.33 < w < 0.34 and m.coef[0, 1] == pytest.approx(-w)
    assert m.intercept == pytest.approx([0, 0], abs=1e-9)
    assert m.probs(np.array([[1.0]]))[0, 0] == pytest.approx(1 / (1 + math.exp(-2 * w)))


def test_with_no_features_the_intercepts_give_the_class_shares():
    # 3 "a", 1 "b": the unpenalized intercepts reach p(a) = 3/4
    m = logreg.fit(np.zeros((4, 1)), ["a", "a", "a", "b"], c=1.0)
    assert m.probs(np.zeros((1, 1)))[0] == pytest.approx([0.75, 0.25], abs=1e-6)
    # balanced weights count each class as a whole: 1/2 each
    b = logreg.fit(np.zeros((4, 1)), ["a", "a", "a", "b"], c=1.0, class_weight="balanced")
    assert b.probs(np.zeros((1, 1)))[0] == pytest.approx([0.5, 0.5], abs=1e-6)


def test_balanced_weights_are_scikit_learns():
    w = logreg.sample_weights(["a", "a", "a", "b"], ("a", "b"), "balanced")
    assert w.tolist() == pytest.approx([4 / 6, 4 / 6, 4 / 6, 2.0])


def test_a_smaller_c_shrinks_the_weights():
    x, y = np.array([[1.0], [2.0], [-1.0], [-2.0]]), ["a", "a", "b", "b"]
    strong, weak = logreg.fit(x, y, c=0.01), logreg.fit(x, y, c=10.0)
    assert abs(strong.coef).sum() < abs(weak.coef).sum()


def test_three_classes_probabilities_sum_to_one_and_the_fit_converged():
    rng = np.random.default_rng(0)  # the test's data only; the fit draws nothing
    x = rng.normal(size=(60, 4))
    y = [("a", "b", "c")[int(np.argmax(r[:3]))] for r in x]
    m = logreg.fit(x, y, c=1.0)
    p = m.probs(x)
    assert p.shape == (60, 3) and np.allclose(p.sum(axis=1), 1)
    # the gradient is ~0 at the optimum: more steps don't lower the objective
    longer = logreg.fit(x, y, c=1.0, iterations=6000)
    assert logreg.objective(m, x, y, c=1.0) == pytest.approx(
        logreg.objective(longer, x, y, c=1.0), abs=1e-9
    )
    assert np.mean(np.array(m.classes)[p.argmax(axis=1)] == np.array(y)) > 0.9


def test_the_fit_is_deterministic_and_round_trips():
    x, y = np.array([[0.0, 1.0], [1.0, 0.0], [1.0, 1.0]]), ["a", "b", "a"]
    one, two = logreg.fit(x, y, c=1.0), logreg.fit(x, y, c=1.0)
    assert json.dumps(one.to_json()) == json.dumps(two.to_json())
    back = logreg.Model.from_json(json.loads(json.dumps(one.to_json())))
    assert np.array_equal(back.probs(x), one.probs(x))


def test_a_named_class_no_sample_has_keeps_its_place():
    m = logreg.fit(np.array([[1.0], [-1.0]]), ["a", "b"], c=1.0, classes=("a", "b", "c"))
    assert m.classes == ("a", "b", "c") and m.probs(np.array([[0.0]]))[0, 2] < 0.05


@pytest.mark.parametrize(
    ("kw", "match"),
    [
        ({"c": 0}, "positive"),
        ({"c": 1, "class_weight": "auto"}, "balanced"),
        ({"c": 1, "classes": ("a",)}, "aren't among"),
    ],
)
def test_bad_settings_are_refused(kw, match):
    with pytest.raises(ValueError, match=match):
        logreg.fit(np.array([[1.0], [-1.0]]), ["a", "b"], **kw)
