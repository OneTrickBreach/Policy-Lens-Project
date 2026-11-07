"""Wilson score intervals: every proportion we report carries one (PLAN.md §11.1).

Wilson, not the normal approximation, because our counts are small and often zero: with no
false approvals the normal interval collapses to [0, 0], while Wilson's upper bound is
z²/(n + z²), the number §11.1's sample sizes come from.
"""

import math
from dataclasses import dataclass
from statistics import NormalDist


@dataclass(frozen=True)
class Proportion:
    """`successes` of `n`, with its two-sided Wilson interval. `point` is None when n is 0."""

    successes: int
    n: int
    point: float | None
    low: float
    high: float
    confidence: float = 0.95

    def __str__(self) -> str:
        if self.point is None:
            return "n/a (n = 0)"
        interval = f"[{self.low:.3f}, {self.high:.3f}]"
        return f"{self.point:.3f} {interval} ({self.successes}/{self.n}, {self.confidence:.0%} CI)"


# The 97.5th percentile of the standard normal, correctly rounded to a double. NormalDist's
# inv_cdf leans on the platform's math library and lands a few units in the last place off,
# differently per machine (1.9599639845400536 on the Track C machine, ...534 on another), so
# the same counts gave intervals that differed in the 16th digit. Every 95% interval uses this.
Z_95 = 1.9599639845400543


def z_for(confidence: float) -> float:
    if not 0 < confidence < 1:
        raise ValueError(f"confidence must lie in (0, 1), not {confidence}")
    if confidence == 0.95:
        return Z_95
    return NormalDist().inv_cdf(0.5 + confidence / 2)


def _count(name: str, value) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    return value


def wilson(successes: int, n: int, *, confidence: float = 0.95) -> Proportion:
    """The Wilson score interval for `successes` out of `n` trials.

    With n = 0 there is no information: the interval is [0, 1] and there is no point estimate.
    """
    k, n = _count("successes", successes), _count("n", n)
    if n < 0 or not 0 <= k <= n:
        raise ValueError(f"need 0 <= successes <= n, got {k} of {n}")
    if n == 0:
        return Proportion(0, 0, None, 0.0, 1.0, confidence)
    z = z_for(confidence)
    p = k / n
    z2n = z * z / n
    center = (p + z2n / 2) / (1 + z2n)
    half = z / (1 + z2n) * math.sqrt(p * (1 - p) / n + z2n / (4 * n))
    # The interval always contains p; clamp only the rounding at the edges.
    low = 0.0 if k == 0 else max(0.0, center - half)
    high = 1.0 if k == n else min(1.0, center + half)
    return Proportion(k, n, p, low, high, confidence)


def min_n_for_upper_bound(max_upper: float, events: int = 0, *, confidence: float = 0.95) -> int:
    """The fewest trials with `events` occurrences whose Wilson upper bound is <= `max_upper`.

    §11.1: certifying a false-approval rate under 5% takes at least 73 auto-approved silver
    holdout cases with no false approval, or 110 with one.
    """
    events = _count("events", events)
    if events < 0:
        raise ValueError("events must be >= 0")
    if not 0 < max_upper < 1:
        raise ValueError(f"max_upper must lie in (0, 1), not {max_upper}")
    n = max(events, 1)
    while wilson(events, n, confidence=confidence).high > max_upper:
        n += 1
        if n > 10_000_000:
            raise ValueError(f"no n up to 10^7 reaches an upper bound of {max_upper}")
    return n
