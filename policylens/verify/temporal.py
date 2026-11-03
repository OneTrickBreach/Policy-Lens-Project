"""The onset-date check for temporal leaves (D-042): code, not a model, reads a dated onset
against the case's request date.

C2's claim is that symptoms persisted through at least four weeks of conservative care. An
episode that began less than four weeks before the request makes that false, but only date
arithmetic shows it: "Onset: 2025-11-29." says nothing to an NLI model that doesn't know the
request date, and NLI models don't subtract dates reliably. So when a cited span holds the
back-pain episode's onset date and that date is under 28 days before the request, stage 2
reads the span as refuting the claim, whatever any model would say. An older onset settles
nothing on its own: four weeks of care and persisting symptoms still need their own quote.

The onset must be the episode's, never another condition's ("Condition: Influenza ...
Onset: ..."):
- coded: a rendered FHIR Condition whose "Condition:" line names the episode (low back
  pain, sciatica, lumbar or radicular pain), with the span on its "Onset:" line;
- narrative: the episode named, then "began", "started" or "onset" and the date, in one
  sentence or line, with the date inside the span.
"""

import re
from datetime import date

from policylens.schemas import Document, SourceSpan

FOUR_WEEKS_DAYS = 28
_EPISODE = r"(?:low back pain|back pain|lumbago|sciatica|lumbar\w*|radicul\w*)"
_MONTH = ("january|february|march|april|may|june|july|august|september|october|november|"
          "december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec")  # fmt: skip
_DATE = re.compile(
    rf"(?P<iso>\b\d{{4}}-\d{{2}}-\d{{2}}\b)"
    rf"|(?P<us>\b\d{{1,2}}/\d{{1,2}}/\d{{4}}\b)"
    rf"|(?P<named>\b(?:{_MONTH})\.? \d{{1,2}}(?:st|nd|rd|th)?,? \d{{4}}\b)",
    re.IGNORECASE,
)
_CONDITION = re.compile(rf"^Condition: [^\n]*\b{_EPISODE}\b", re.IGNORECASE | re.MULTILINE)
_ONSET_LINE = re.compile(r"^Onset: ", re.MULTILINE)
# The episode, then its start, then the date, with no sentence or line break between.
_NARRATIVE = re.compile(
    rf"(?:\b{_EPISODE}\b[^.\n;]{{0,60}}?\b(?:began|begun|started|starting|onset)\b"
    rf"|\bonset of (?:the |his |her )?{_EPISODE}\b)[^.\n;]{{0,20}}?$",
    re.IGNORECASE,
)
_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], start=1)}  # fmt: skip


def _parse(m: re.Match) -> date | None:
    try:
        if m["iso"]:
            y, mo, d = (int(x) for x in m["iso"].split("-"))
        elif m["us"]:
            mo, d, y = (int(x) for x in m["us"].split("/"))
        else:
            words = re.sub(r"[.,]|(?<=\d)(?:st|nd|rd|th)", "", m["named"]).split()
            name = words[0].lower()
            mo = next(n for full, n in _MONTHS.items() if full.startswith(name[:3]))
            d, y = int(words[1]), int(words[2])
        return date(y, mo, d)
    except ValueError:
        return None  # not a calendar date, such as 2025-02-30


def onset_dates(span: SourceSpan, doc: Document) -> list[date]:
    """The episode's onset dates the span holds."""
    text, found = doc.text, []
    coded_doc = _CONDITION.search(text) is not None
    for m in _DATE.finditer(text):
        if m.end() <= span.start_char or m.start() >= span.end_char:
            continue  # the date must be in the cited text
        line_start = text.rfind("\n", 0, m.start()) + 1
        coded = coded_doc and _ONSET_LINE.match(text, line_start) is not None
        named = coded or _NARRATIVE.search(text, line_start, m.start())
        if named and (when := _parse(m)) is not None:
            found.append(when)
    return found


def too_recent(span: SourceSpan, doc: Document, requested_on: date) -> bool:
    """True when the span holds an episode onset less than four weeks before the request.
    An onset after the request date is read as a typo, never as recent."""
    return any(0 <= (requested_on - d).days < FOUR_WEEKS_DAYS for d in onset_dates(span, doc))
