"""A multinomial logistic regression with an L2 penalty, in numpy only (cards F1, F2, F3).

The objective is scikit-learn's, scaled by 1/n: the mean (weighted) cross-entropy over the
samples plus ||W||² / (2·C·n), where n is the sum of the sample weights. The intercepts are
not penalized. C is the card's regularization: smaller C, stronger penalty, simpler model.

**Deterministic.** The weights start at zero and take a fixed number of steps of Nesterov's
accelerated gradient, with the step 1/L from a bound on the Hessian (Böhning: the softmax
cross-entropy's Hessian is at most ½·XᵀX/n, plus the penalty), so the same data always gives
the same bytes. Nothing here draws a random number: a row's randomness comes only from its
card's seeds (F2's hard-negative sample, F3's bootstrap), applied to the data before the fit.

**Class weight** "balanced" gives each sample n / (K · count of its class), as scikit-learn
does; None gives every sample 1.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

LOGREG_VERSION = "logreg-v1"
ITERATIONS = 2000
POWER_ITERATIONS = 50


@dataclass(frozen=True)
class Model:
    classes: tuple[str, ...]
    coef: np.ndarray  # (features, classes)
    intercept: np.ndarray  # (classes,)

    def logits(self, x: np.ndarray) -> np.ndarray:
        return np.asarray(x, dtype=np.float64) @ self.coef + self.intercept

    def probs(self, x: np.ndarray) -> np.ndarray:
        return softmax(self.logits(x))

    def to_json(self) -> dict:
        return {"version": LOGREG_VERSION, "classes": list(self.classes),
                "coef": self.coef.tolist(), "intercept": self.intercept.tolist()}  # fmt: skip

    @classmethod
    def from_json(cls, obj: dict) -> "Model":
        if obj.get("version") != LOGREG_VERSION:
            raise ValueError(f"a {obj.get('version')} model, not {LOGREG_VERSION}")
        coef = np.asarray(obj["coef"], dtype=np.float64).reshape(-1, len(obj["classes"]))
        return cls(tuple(obj["classes"]), coef, np.asarray(obj["intercept"], dtype=np.float64))


def softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def sample_weights(y: Sequence[str], classes: Sequence[str],
                   class_weight: str | None) -> np.ndarray:  # fmt: skip
    if class_weight is None:
        return np.ones(len(y))
    if class_weight != "balanced":
        raise ValueError(f"class_weight is None or 'balanced', not {class_weight!r}")
    counts = {c: sum(v == c for v in y) for c in classes}
    present = [c for c in classes if counts[c]]
    return np.array([len(y) / (len(present) * counts[v]) for v in y])


def _largest_singular_sq(x: np.ndarray) -> float:
    """σ_max(X)², by power iteration from a fixed start (no random vector)."""
    if x.size == 0:
        return 0.0
    v = np.ones(x.shape[1]) / np.sqrt(x.shape[1])
    s = 0.0
    for _ in range(POWER_ITERATIONS):
        w = x.T @ (x @ v)
        s = float(np.linalg.norm(w))
        if s == 0.0:
            return 0.0
        v = w / s
    return s


def fit(x: np.ndarray, y: Sequence[str], *, c: float, class_weight: str | None = None,
        classes: Sequence[str] | None = None, iterations: int = ITERATIONS) -> Model:  # fmt: skip
    """Fit on rows `x` (samples × features) with labels `y`. `classes` fixes the order (and may
    name a class no sample has; it then gets only its intercept's pull towards nothing)."""
    if c <= 0:
        raise ValueError("C must be positive")
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 2 or x.shape[0] != len(y) or not len(y):
        raise ValueError("x is samples × features, with one label per sample")
    classes = tuple(classes) if classes is not None else tuple(sorted(set(y)))
    if missing := sorted(set(y) - set(classes)):
        raise ValueError(f"labels {missing} aren't among the classes")
    index = {k: i for i, k in enumerate(classes)}
    target = np.zeros((len(y), len(classes)))
    target[np.arange(len(y)), [index[v] for v in y]] = 1.0
    s = sample_weights(y, classes, class_weight)
    n = float(s.sum())
    lam = 1.0 / (c * n)
    # Böhning's bound, on the features with a column of ones for the intercept
    xa = np.hstack([x, np.ones((x.shape[0], 1))])
    step = 1.0 / (0.5 * _largest_singular_sq(xa * np.sqrt(s)[:, None]) / n + lam)
    penalty = np.ones(xa.shape[1])
    penalty[-1] = 0.0  # the intercept isn't penalized
    w = np.zeros((xa.shape[1], len(classes)))
    prev, t = w.copy(), 1.0
    for _ in range(iterations):
        t_next = (1.0 + np.sqrt(1.0 + 4.0 * t * t)) / 2.0
        look = w + ((t - 1.0) / t_next) * (w - prev)
        p = softmax(xa @ look)
        grad = xa.T @ ((p - target) * s[:, None]) / n + lam * penalty[:, None] * look
        prev, w, t = w, look - step * grad, t_next
    return Model(classes, w[:-1], w[-1])


def objective(model: Model, x: np.ndarray, y: Sequence[str], *, c: float,
              class_weight: str | None = None) -> float:  # fmt: skip
    """The fitted objective, for checking convergence."""
    index = {k: i for i, k in enumerate(model.classes)}
    s = sample_weights(y, model.classes, class_weight)
    p = model.probs(x)[np.arange(len(y)), [index[v] for v in y]]
    n = float(s.sum())
    return float((s * -np.log(p)).sum() / n + (model.coef**2).sum() / (2 * c * n))
