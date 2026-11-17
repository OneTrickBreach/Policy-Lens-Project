"""Stated durations, in weeks: card F2's "any duration in the span, converted to weeks, minus the
duration the claim requires", and card F3's "durations converted to weeks against the
requirement".

A duration is a number and a unit: "six weeks", "3 months", "1 yr", "10 days", "a week",
"a couple of months", or a range, "6-8 weeks", "two to three months", kept as its low and high
ends. A duration followed by "ago" says when something happened, not how long it lasted
("started PT 2 weeks ago"), so it is marked `ago`, since a near-miss often reads that way.
A vague duration names a span of time with no number ("over the spring", "a few weeks",
"for some time"): it is counted, never converted, because its length comes from the record,
never from the note (difficulty taxonomy, VAGUE_DURATION).

Dates are not durations: the onset check reads them by date arithmetic (verify/temporal.py,
D-043). Every duration carries character offsets into the text it was given (D-016).
"""

import re
from dataclasses import dataclass

DURATIONS_VERSION = "durations-v1"
WEEKS_PER = {"day": 1 / 7, "week": 1.0, "wk": 1.0, "fortnight": 2.0, "month": 52 / 12,
             "mo": 52 / 12, "year": 52.0, "yr": 52.0}  # fmt: skip
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
                "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "a couple of": 2,
                "a couple": 2, "couple of": 2, "half a": 0.5, "a half": 0.5}  # fmt: skip
_WORDS = sorted(NUMBER_WORDS, key=len, reverse=True)  # longest first: "a couple of" before "a"
_NUM = r"\d+(?:\.\d+)?|" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in _WORDS)
_UNIT = r"(?P<unit>days?|weeks?|wks?|fortnights?|months?|mos?|years?|yrs?)\b"
DURATION = re.compile(
    rf"\b(?P<low>{_NUM})(?:\s*(?:-|–|to)\s*(?P<high>{_NUM}))?[\s-]*{_UNIT}"
    rf"(?P<ago>\s+ago\b)?",
    re.IGNORECASE,
)
VAGUE = re.compile(
    r"\b(?:a few|several|a number of|some|many|multiple)\s+(?:days|weeks|months|years)\b"
    r"|\bover the (?:spring|summer|fall|autumn|winter|past (?:while|few))\b"
    r"|\bfor (?:some time|a while|a bit|ages)\b|\b(?:recently|a while back|in the past)\b",
    re.IGNORECASE,
)
REQUIRED = re.compile(rf"\bat least\s+(?P<low>{_NUM})\s*{_UNIT}", re.IGNORECASE)


@dataclass(frozen=True)
class Duration:
    start: int
    end: int
    low_weeks: float
    high_weeks: float
    ago: bool


def _number(s: str) -> float:
    s = re.sub(r"\s+", " ", s.lower())
    return float(NUMBER_WORDS[s]) if s in NUMBER_WORDS else float(s)


def _unit(s: str) -> float:
    return WEEKS_PER[s.lower().rstrip("s")]  # "mos" → "mo", "wks" → "wk"


def durations(text: str) -> list[Duration]:
    """Every stated duration, in order. A range keeps both ends; a single value has low ==
    high."""
    out = []
    for m in DURATION.finditer(text):
        per = _unit(m.group("unit"))
        low = _number(m.group("low")) * per
        high = _number(m.group("high")) * per if m.group("high") else low
        out.append(Duration(m.start(), m.end(), min(low, high), max(low, high),
                            bool(m.group("ago"))))  # fmt: skip
    return out


def vague(text: str) -> list[tuple[int, int]]:
    """Offsets of every vague duration, which is never converted to weeks."""
    return [(m.start(), m.end()) for m in VAGUE.finditer(text)]


def required_weeks(claim: str) -> float | None:
    """The duration a claim requires ("at least four weeks of conservative management" → 4.0),
    or None when it names none."""
    m = REQUIRED.search(claim)
    return _number(m.group("low")) * _unit(m.group("unit")) if m else None


def features(text: str, required: float | None = None) -> dict[str, float]:
    """Numbers a logistic regression can weigh. With no duration stated, the week values are
    0 and `dur_any` says so; with no requirement, the comparisons are 0. "ago" durations
    count apart, never as how long care lasted."""
    lasted = [d for d in durations(text) if not d.ago]
    ago = [d for d in durations(text) if d.ago]
    longest = max((d.high_weeks for d in lasted), default=0.0)
    out = {
        "dur_any": float(bool(lasted)),
        "dur_max_weeks": longest,
        "dur_min_weeks": min((d.low_weeks for d in lasted), default=0.0),
        "dur_ago": float(bool(ago)),
        "dur_vague": float(bool(vague(text))),
        "dur_minus_required": 0.0,
        "dur_meets_required": 0.0,
        "dur_short_of_required": 0.0,
    }
    if required is not None and lasted:
        out["dur_minus_required"] = longest - required
        out["dur_meets_required"] = float(longest >= required)
        out["dur_short_of_required"] = float(longest < required)
    return out
