"""Stated durations in weeks (classical rows, shared): on phrases written for these tests."""

import pytest

from policylens.classical import durations as dur


@pytest.mark.parametrize(
    ("text", "low", "high"),
    [
        ("six weeks of therapy", 6, 6),
        ("for 3 months", 3 * 52 / 12, 3 * 52 / 12),
        ("over 1 yr", 52, 52),
        ("14 days", 2, 2),
        ("a week of rest", 1, 1),
        ("a couple of months", 2 * 52 / 12, 2 * 52 / 12),
        ("6-8 weeks", 6, 8),
        ("two to three months", 2 * 52 / 12, 3 * 52 / 12),
        ("a 10-week course", 10, 10),
        ("2.5 wks", 2.5, 2.5),
        ("a fortnight", 2, 2),
    ],
)
def test_durations_convert_to_weeks(text, low, high):
    (d,) = dur.durations(text)
    assert d.low_weeks == pytest.approx(low) and d.high_weeks == pytest.approx(high)
    assert not d.ago


def test_offsets_quote_the_duration():
    text = "Completed eight weeks of exercises, then stopped."
    (d,) = dur.durations(text)
    assert text[d.start : d.end] == "eight weeks"


def test_ago_marks_when_not_how_long():
    (d,) = dur.durations("Started therapy 2 weeks ago.")
    assert d.ago and d.low_weeks == 2
    f = dur.features("Started therapy 2 weeks ago.", required=4)
    assert f["dur_ago"] == 1 and f["dur_any"] == 0 and f["dur_short_of_required"] == 0


@pytest.mark.parametrize(
    "text",
    [
        "went to therapy over the spring",
        "for a few weeks",
        "several months of stretching",
        "for some time",
    ],
)
def test_vague_durations_are_counted_never_converted(text):
    assert dur.durations(text) == []
    assert dur.vague(text) and dur.features(text)["dur_vague"] == 1


def test_dates_and_bare_numbers_are_not_durations():
    assert dur.durations("Onset 2025-11-02; seen 3 times; pain 7/10.") == []


def test_the_claims_requirement():
    assert dur.required_weeks("at least four weeks of conservative management") == 4
    assert dur.required_weeks("At least 6 weeks") == 6
    assert dur.required_weeks("The patient has radicular symptoms.") is None


def test_features_compare_the_longest_duration_with_the_requirement():
    f = dur.features("Two weeks of NSAIDs, then six weeks of therapy.", required=4)
    assert f["dur_any"] == 1 and f["dur_max_weeks"] == 6 and f["dur_min_weeks"] == 2
    assert f["dur_minus_required"] == 2 and f["dur_meets_required"] == 1
    short = dur.features("Started therapy, two weeks so far.", required=4)
    assert short["dur_minus_required"] == -2 and short["dur_short_of_required"] == 1
    assert dur.features("Six weeks of therapy.")["dur_minus_required"] == 0  # no requirement
    none = dur.features("No duration here.", required=4)
    assert none["dur_any"] == 0 and none["dur_minus_required"] == 0
    assert set(none) == set(f) and all(isinstance(v, float) for v in none.values())
