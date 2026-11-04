"""Wilson intervals against hand-computed and published values, and PLAN.md §11.1's numbers."""

import math

import pytest

from policylens.eval.wilson import Proportion, min_n_for_upper_bound, wilson, z_for


# Newcombe (1998), "Two-sided confidence intervals for the single proportion", Statistics in
# Medicine 17:857-872, Table I, method 3 (score interval without continuity correction).
# Each was also worked by hand from the formula with z = 1.959964.
@pytest.mark.parametrize(
    ("k", "n", "low", "high"),
    [
        (81, 263, 0.2553, 0.3662),
        (15, 148, 0.0624, 0.1605),
        (0, 20, 0.0000, 0.1611),
        (1, 29, 0.0061, 0.1718),
    ],
)
def test_published_values(k, n, low, high):
    p = wilson(k, n)
    assert (round(p.low, 4), round(p.high, 4)) == (low, high)
    assert p.point == k / n


def test_zero_events_has_the_closed_form_upper_bound():
    # With no events the upper bound is z²/(n + z²); §11.1 quotes 3.84/(n + 3.84).
    z2 = z_for(0.95) ** 2
    for n in (1, 40, 73, 200):
        assert wilson(0, n).high == pytest.approx(z2 / (n + z2), abs=1e-12)
        assert wilson(0, n).low == 0.0


def test_the_40_case_gold_holdout_can_never_certify_5_percent():
    assert round(wilson(0, 40).high, 3) == 0.088  # "its bound stays at 8.8% or more"


def test_the_silver_holdout_sample_sizes_in_plan():
    assert min_n_for_upper_bound(0.05, events=0) == 73
    assert min_n_for_upper_bound(0.05, events=1) == 110
    assert wilson(0, 72).high > 0.05 >= wilson(0, 73).high
    assert wilson(1, 109).high > 0.05 >= wilson(1, 110).high


def test_all_successes_mirrors_no_successes():
    for n in (1, 7, 50):
        none, every = wilson(0, n), wilson(n, n)
        assert every.high == 1.0
        assert every.low == pytest.approx(1 - none.high)


def test_the_interval_always_contains_the_point_and_stays_in_0_1():
    for n in range(1, 60):
        for k in range(n + 1):
            p = wilson(k, n)
            assert 0.0 <= p.low <= p.point <= p.high <= 1.0


def test_a_higher_confidence_gives_a_wider_interval():
    narrow, wide = wilson(10, 50, confidence=0.90), wilson(10, 50, confidence=0.99)
    assert wide.low < narrow.low and wide.high > narrow.high
    assert z_for(0.95) == pytest.approx(1.959964, abs=1e-6)


def test_the_95_percent_z_is_a_constant_so_every_machine_gets_the_same_bytes():
    # The 0.975 normal quantile, 1.959963984540054235..., correctly rounded to a double. The
    # library inverse CDF differs per machine in the last place; the constant doesn't.
    from decimal import Decimal

    assert z_for(0.95) == float(Decimal("1.959963984540054235524594430520551528"))
    assert wilson(3, 20) == wilson(3, 20, confidence=0.95)


def test_no_trials_means_no_information():
    p = wilson(0, 0)
    assert (p.point, p.low, p.high) == (None, 0.0, 1.0)
    assert str(p) == "n/a (n = 0)"


@pytest.mark.parametrize(("k", "n"), [(-1, 5), (6, 5), (0, -1)])
def test_impossible_counts_are_refused(k, n):
    with pytest.raises(ValueError):
        wilson(k, n)


@pytest.mark.parametrize(("k", "n"), [(True, 5), (1.0, 5), (1, "5")])
def test_counts_must_be_ints(k, n):
    with pytest.raises(TypeError):
        wilson(k, n)


@pytest.mark.parametrize("confidence", [0, 1, 1.5, -0.1])
def test_a_confidence_outside_0_1_is_refused(confidence):
    with pytest.raises(ValueError):
        wilson(1, 2, confidence=confidence)


def test_str_reports_the_count_and_the_level():
    assert str(wilson(1, 29)) == "0.034 [0.006, 0.172] (1/29, 95% CI)"


def test_proportion_is_immutable():
    p = wilson(1, 2)
    assert isinstance(p, Proportion)
    with pytest.raises(AttributeError):
        p.low = 0.0  # type: ignore[misc]
    assert not math.isnan(p.high)
