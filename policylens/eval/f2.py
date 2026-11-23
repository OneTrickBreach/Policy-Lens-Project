"""C11.1: card F2's comparison measures (fields 5 to 10), for `scripts/f2_compare.py`.

Pure functions on scores, labels and verdicts; the script reads the data and runs the rows.
- **Calibration** (field 8): Platt scaling fit on validation, then the expected calibration
  error (10 equal-mass bins, or one bin per raw value for a score with few values, as
  Inkling's 0, 1/3, 2/3, 1) and the Brier score on dev-test.
- **McNemar's exact test** (field 10 b): on the same slice pairs, two-sided, p < 0.05.
- **The rule** (field 10): eligibility on four conditions, then the earliest eligible row in
  the card's order unless a later one catches significantly more near-misses than every
  earlier eligible one; Inkling also has to beat the other three on the slice; ties go to the
  simpler row. With none eligible, stage 2 is advisory and the best catcher runs as a veto.
"""

import math
import statistics
from collections.abc import Mapping, Sequence

import numpy as np

ORDER = ("baseline", "classical", "deep", "foundation")  # field 10 (b): simplest first
FOUNDATION = "foundation"
# field 10 (a): Wilson lower bound of support precision, disagreement with the gold support
# labels, support recall, and ECE
PRECISION_LOW_MIN, DISAGREEMENT_MAX, RECALL_MIN, ECE_MAX = 0.95, 0.10, 0.80, 0.10
ALPHA = 0.05
BINS = 10


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


def platt_fit(scores: Sequence[float], labels: Sequence[bool]) -> tuple[float, float]:
    """(a, b) of p = sigmoid(a * score + b), fit by Newton's method on the log loss with
    Platt's smoothed targets, so separable data can't send the weights to infinity."""
    s, y = np.asarray(scores, float), np.asarray(labels, bool)
    pos, neg = int(y.sum()), int((~y).sum())
    if not pos or not neg:
        raise ValueError(f"Platt scaling needs both labels; got {pos} positive, {neg} negative")
    t = np.where(y, (pos + 1) / (pos + 2), 1 / (neg + 2))
    a, b = 1.0, 0.0
    for _ in range(200):
        p = _sigmoid(a * s + b)
        w = p * (1 - p) + 1e-12
        g = np.array([np.sum((p - t) * s), np.sum(p - t)])
        h = np.array([[np.sum(w * s * s), np.sum(w * s)], [np.sum(w * s), np.sum(w)]])
        step = np.linalg.solve(h + 1e-9 * np.eye(2), g)
        a, b = a - step[0], b - step[1]
        if np.max(np.abs(step)) < 1e-10:
            break
    return float(a), float(b)


def platt_apply(ab: tuple[float, float], scores: Sequence[float]) -> list[float]:
    a, b = ab
    return [float(x) for x in _sigmoid(a * np.asarray(scores, float) + b)]


def ece(probs: Sequence[float], labels: Sequence[bool],
        groups: Sequence[float] | None = None) -> float:  # fmt: skip
    """Expected calibration error: |mean probability - share true| per bin, weighted by the
    bin's size. Bins are 10 of equal mass by probability, or, with `groups`, one per distinct
    group value (the raw score, for a score with few values)."""
    p, y = np.asarray(probs, float), np.asarray(labels, float)
    if not len(p):
        raise ValueError("ECE of no items")
    if groups is not None:
        g = np.asarray(groups, float)
        bins = [np.flatnonzero(g == v) for v in np.unique(g)]
    else:
        bins = [b for b in np.array_split(np.argsort(p, kind="stable"), BINS) if len(b)]
    return float(sum(len(b) / len(p) * abs(p[b].mean() - y[b].mean()) for b in bins))


def brier(probs: Sequence[float], labels: Sequence[bool]) -> float:
    p, y = np.asarray(probs, float), np.asarray(labels, float)
    return float(np.mean((p - y) ** 2))


def mcnemar(a: Sequence[bool], b: Sequence[bool]) -> dict:
    """McNemar's exact test on paired outcomes (True = caught): `only_a` pairs only A
    caught, `only_b` only B; two-sided binomial p under no difference."""
    if len(a) != len(b):
        raise ValueError("McNemar needs the same pairs for both rows")
    only_a = sum(x and not y for x, y in zip(a, b, strict=True))
    only_b = sum(y and not x for x, y in zip(a, b, strict=True))
    n = only_a + only_b
    tail = sum(math.comb(n, k) for k in range(min(only_a, only_b) + 1)) / 2**n if n else 1.0
    return {"only_a": only_a, "only_b": only_b, "p": min(1.0, 2 * tail)}


def beats(later: Sequence[bool], earlier: Sequence[bool]) -> bool:
    """Whether `later` catches significantly more of the same pairs than `earlier`."""
    t = mcnemar(later, earlier)
    return t["only_a"] > t["only_b"] and t["p"] < ALPHA


def spread(values: Sequence[float]) -> dict:
    """Mean and sample SD across seeds (SD 0 for one seed), with the seed count."""
    vals = [float(v) for v in values]
    return {"mean": statistics.fmean(vals), "sd": statistics.stdev(vals) if len(vals) > 1 else 0.0,
            "seeds": len(vals)}  # fmt: skip


def median_seed(catch: Mapping[str, float]) -> str:
    """The seed at the median slice catch rate (field 9; the lower middle for an even count,
    ties broken by seed name)."""
    ranked = sorted(catch, key=lambda s: (catch[s], s))
    return ranked[(len(ranked) - 1) // 2]


def eligible(precision_low: float, disagreement: float, recall: float, ece_value: float) -> dict:
    checks = {
        "precision_low": precision_low >= PRECISION_LOW_MIN,
        "disagreement": disagreement <= DISAGREEMENT_MAX,
        "recall": recall >= RECALL_MIN,
        "ece": ece_value <= ECE_MAX,
    }
    return {"eligible": all(checks.values()), "checks": checks}


def apply_rule(is_eligible: Mapping[str, bool], caught: Mapping[str, Sequence[bool]]) -> dict:
    """Field 10's choice from each row's eligibility and its slice outcomes (at its median
    seed). Returns the chosen row (None if none is eligible), the steps, and the fallback."""
    steps, chosen, earlier = [], None, []
    for row in ORDER:
        if row not in is_eligible:
            continue
        if not is_eligible[row]:
            steps.append(f"{row}: not eligible")
            continue
        if chosen is None:
            chosen = row
            steps.append(f"{row}: the earliest eligible row")
        elif all(beats(caught[row], caught[e]) for e in earlier):
            steps.append(f"{row}: catches significantly more near-misses than every "
                         f"earlier eligible row ({', '.join(earlier)}), so it replaces "
                         f"{chosen}")  # fmt: skip
            chosen = row
        else:
            steps.append(f"{row}: eligible, but no significant gain over every earlier "
                         "eligible row; the simpler row stays")  # fmt: skip
        earlier.append(row)
    if chosen == FOUNDATION:
        others = [r for r in ORDER if r != FOUNDATION and r in caught]
        if not all(beats(caught[FOUNDATION], caught[r]) for r in others):
            steps.append("foundation doesn't beat every other row on the slice (field 10 c), "
                         "so the choice falls back to the non-foundation rows")  # fmt: skip
            rest = apply_rule({r: e for r, e in is_eligible.items() if r != FOUNDATION}, caught)
            return {**rest, "steps": steps + [f"without foundation: {s}" for s in rest["steps"]]}
    if chosen is None:

        def rate(r):
            return sum(caught[r]) / max(len(caught[r]), 1), -ORDER.index(r)

        veto = max((r for r in ORDER if r in caught), key=rate)
        return {"chosen": None, "advisory": True, "veto": veto,
                "steps": steps + ["no row is eligible: stage 2 stays advisory (field 11), "
                                  f"and {veto}, the best near-miss catcher, runs as a "
                                  "veto"]}  # fmt: skip
    return {"chosen": chosen, "advisory": False, "veto": None, "steps": steps}
