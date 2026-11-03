"""The onset-date check for temporal leaves (D-043): code, not a model, reads a dated onset
against the case's request date.

C2's claim is that symptoms persisted through at least four weeks of conservative care. An
episode that began less than four weeks before the request makes that false, but only date
arithmetic shows it: "Onset: 2025-11-29." says nothing to an NLI model that doesn't know the
request date, and NLI models don't subtract dates reliably. So when a cited span holds the
back-pain episode's onset and every day that onset could be is under 28 days before the
request, stage 2 reads the span as refuting the claim, whatever any model would say. Exactly
four weeks is enough (rubric C2). An older onset settles nothing on its own: four weeks of
care and persisting symptoms still need their own quote.

Only a date the quote gives as the symptoms' start counts (Track A, Nov 2). Visit, order,
imaging, PT and medication-start dates never do: "Started meloxicam on <date>" is care, and
care shorter than four weeks is NOT_DOCUMENTED, not NOT_MET. The onset must also be the
episode's, never another condition's ("Condition: Influenza ... Onset: ..."):
- coded: a rendered FHIR Condition whose "Condition:" line names the episode (low back
  pain, sciatica, lumbar or radicular pain), with the span on its "Onset:" line;
- narrative: the episode or "symptoms", then "began"/"started" (right after it), "onset" or
  "since", then the date, in one sentence or line: "low back pain that began on <date>",
  "sciatica, onset <date>", "onset of back pain: <date>", "symptoms since <date>".
The date must be in the cited text. A month and year ("since November 2025") is read as
its first day, so it settles C2 only if every day of that month would; any vaguer date
("early this year") settles nothing and goes to the model as before. An onset after the
request date settles nothing.
"""

import calendar
import re
from datetime import date

from policylens.schemas import Document, SourceSpan

FOUR_WEEKS_DAYS = 28
_EPISODE = r"(?:low back pain|back pain|lumbago|sciatica|lumbar\w*|radicul\w*)"
_SUBJECT = rf"(?:{_EPISODE}|symptoms?)"
_MONTH = ("january|february|march|april|may|june|july|august|september|october|november|"
          "december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec")  # fmt: skip
_DATE = re.compile(
    rf"(?P<iso>\b\d{{4}}-\d{{2}}-\d{{2}}\b)"
    rf"|(?P<us>\b\d{{1,2}}/\d{{1,2}}/\d{{4}}\b)"
    rf"|(?P<named>\b(?:{_MONTH})\.? \d{{1,2}}(?:st|nd|rd|th)?,? \d{{4}}\b)"
    rf"|(?P<month>\b(?:{_MONTH})\.? \d{{4}}\b)",
    re.IGNORECASE,
)
_CONDITION = re.compile(rf"^Condition: [^\n]*\b{_EPISODE}\b", re.IGNORECASE | re.MULTILINE)
_ONSET_LINE = re.compile(r"^Onset: ", re.MULTILINE)
# Each ends where the date starts (the search's endpos), so the words name that date.
_NARRATIVE = re.compile(
    rf"(?:\b{_SUBJECT}\b(?:\s+(?:that|which|first|initially|has|had|have))*"
    rf"\s+(?:began|begun|started|starting)\b(?:\s+(?:on|in|around|about))?"
    rf"|\b{_SUBJECT}\b\s*[,:(-]?\s*(?:with\s+)?onset\b(?:\s+(?:on|in))?"
    rf"|\bonset of (?:the |his |her |this )?{_SUBJECT}\b(?:\s+(?:was|on|in))?"
    rf"|\b{_SUBJECT}\b(?:\s+(?:present|ongoing|persisting))?\s+since)\s*:?\s*$",
    re.IGNORECASE,
)
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december"]  # fmt: skip


def _month(word: str) -> int:
    return next(i for i, m in enumerate(_MONTHS, start=1) if m.startswith(word.lower()[:3]))


def _parse(m: re.Match) -> tuple[date, date] | None:
    """The first and last day the date could mean, or None for no such date (2025-02-30)."""
    try:
        if m["iso"]:
            y, mo, d = (int(x) for x in m["iso"].split("-"))
        elif m["us"]:
            mo, d, y = (int(x) for x in m["us"].split("/"))
        elif m["named"]:
            words = re.sub(r"[.,]|(?<=\d)(?:st|nd|rd|th)", "", m["named"]).split()
            mo, d, y = _month(words[0]), int(words[1]), int(words[2])
        else:
            words = m["month"].replace(".", "").split()
            mo, y = _month(words[0]), int(words[1])
            return date(y, mo, 1), date(y, mo, calendar.monthrange(y, mo)[1])
        return date(y, mo, d), date(y, mo, d)
    except ValueError:
        return None


def onset_dates(span: SourceSpan, doc: Document) -> list[tuple[date, date]]:
    """The episode's onset dates the span holds, each as the first and last day it could be."""
    text, found = doc.text, []
    coded_doc = _CONDITION.search(text) is not None
    for m in _DATE.finditer(text):
        if m.end() <= span.start_char or m.start() >= span.end_char:
            continue  # the date must be in the cited text
        line_start = text.rfind("\n", 0, m.start()) + 1
        coded = coded_doc and m["iso"] and _ONSET_LINE.match(text, line_start) is not None
        named = coded or _NARRATIVE.search(text, line_start, m.start())
        if named and (when := _parse(m)) is not None:
            found.append(when)
    return found


def record_start(doc: Document, start: int) -> int:
    """Where a citation of the coded onset line at `start` should begin: at the rendered
    record's "Condition:" line, so the quote names whose onset it is. Any other start stays."""
    m = _CONDITION.search(doc.text, 0, start)
    return m.start() if m and doc.text.startswith("Onset: ", start) else start


def too_recent(span: SourceSpan, doc: Document, requested_on: date) -> bool:
    """True when the span holds an episode onset whose every possible day is under four
    weeks before the request. An onset after the request date settles nothing."""
    return any(
        first <= requested_on and (requested_on - first).days < FOUR_WEEKS_DAYS
        for first, _ in onset_dates(span, doc)
    )
