"""The convergence report (classical/convergence.py), on small data written here."""

import numpy as np
import pytest

from policylens.classical import convergence, logreg

X = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0], [0.5, 0.2], [0.1, 0.9]])
Y = ["a", "b", "a", "a", "b"]


@pytest.mark.parametrize("cw", [None, "balanced"])
def test_the_gradient_is_the_objectives(cw):
    # Central differences of logreg.objective, weight by weight and intercept by intercept.
    m = logreg.fit(X, Y, c=1.0, class_weight=cw, classes=("a", "b"), iterations=5)
    g = convergence.gradient(m, X, Y, c=1.0, class_weight=cw)
    w = np.vstack([m.coef, m.intercept[None, :]])
    num = np.zeros_like(w)
    for i in range(w.shape[0]):
        for j in range(w.shape[1]):
            for sign in (1, -1):
                v = w.copy()
                v[i, j] += sign * 1e-6
                mm = logreg.Model(m.classes, v[:-1], v[-1])
                num[i, j] += sign * logreg.objective(mm, X, Y, c=1.0, class_weight=cw) / 2e-6
    assert np.allclose(g, num, atol=1e-6)


def test_a_small_fit_converges_and_its_report_says_so():
    r, fit = convergence.report(X, Y, c=1.0, class_weight=None, classes=("a", "b"))
    assert r["converged"] and r["grad_ratio"] <= convergence.GRAD_RATIO
    assert abs(r["objective_change_last_100"]) < 1e-9
    assert r["objective"] == pytest.approx(logreg.objective(fit, X, Y, c=1.0))
    assert r["grad_norm_at_start"] > r["grad_norm"]


def test_a_separable_fit_with_almost_no_penalty_is_not_converged():
    # x0 > x1 separates the classes, so with almost no penalty the weights keep growing.
    r, _ = convergence.report(X, Y, c=1e8, class_weight=None, classes=("a", "b"))
    assert not r["converged"]


def test_a_refit_that_isnt_the_frozen_model_stops_the_report():
    _, fit = convergence.report(X, Y, c=1.0, class_weight=None, classes=("a", "b"))
    convergence._same(fit, fit.to_json())
    other = logreg.fit(X, Y, c=2.0, classes=("a", "b")).to_json()
    with pytest.raises(AssertionError, match="isn't the frozen model"):
        convergence._same(fit, other)
