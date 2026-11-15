"""Negation cues and their scope, after NegEx (Chapman et al., 2001): card F2's pair features
and card F3's cue counts.

A cue negates the words after it ("denies fever"), or, for a few, the words before it
("fever is ruled out"). Its scope runs at most WINDOW words, and stops early at:
- a terminator: "but", "however", "although", "except", "aside from", and the like;
- a clause break: ";", ":", ".", "?", "!", or a line end.

A comma never ends a scope, so a review-of-systems list stays negated ("denies fever,
chills, or night sweats"). That is also NegEx's known miss: "no numbness, worsening
weakness" negates the weakness too, while "no numbness; worsening weakness" and "no
numbness but worsening weakness" don't. Pseudo-negations look like cues and aren't ("no
change", "not only", "without difficulty"); they negate nothing.

Every result carries character offsets into the text it was given (D-016), so a feature can
always be traced to the words that made it. Nothing here was written from dev-test or
holdout text: the cue lists are NegEx's, plus the negation cues the difficulty taxonomy
names for every partition (docs/difficulty-taxonomy.md, "Injections").
"""

import re
from dataclasses import dataclass

NEGEX_VERSION = "negex-v1"
WINDOW = 5  # words a cue reaches, as in NegEx

# Longest first, so "no evidence of" wins over "no".
# "absent" alone is left out: "absent ankle reflexes" is a finding, not a negation.
PRE = ("no evidence of", "no signs of", "no sign of", "no history of", "no complaints of",
       "negative for", "free of", "absence of", "rules out", "ruled out", "denies",
       "denied", "deny", "denying", "without", "never", "not", "no", "none", "nor",
       "cannot", "can't", "doesn't", "does not", "did not", "didn't")  # fmt: skip
POST = ("was ruled out", "were ruled out", "is ruled out", "has been ruled out",
        "is negative", "was negative", "were negative", "unlikely", "is absent",
        "was absent", "not seen", "not present", "not found")  # fmt: skip
PSEUDO = ("no change", "no further", "no increase", "no significant change", "not only",
          "not necessarily", "not certain if", "not certain whether", "without difficulty",
          "gram negative", "no longer", "not limited to")  # fmt: skip
# The last five end a denial where the same sentence goes on to report a finding: a compound
# negation ("denies fever, reports weight loss"; taxonomy, CMP- templates).
TERMINATORS = ("but", "however", "although", "though", "except", "aside from", "apart from",
               "yet", "which", "secondary to", "presents with", "complains of", "reports",
               "endorses", "positive for")  # fmt: skip
_BREAK = re.compile(r"[;:.?!\n]")
_WORD = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?")


def _phrases(words: tuple[str, ...]) -> re.Pattern:
    alts = sorted(words, key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in alts)
                      + r")\b", re.IGNORECASE)  # fmt: skip


_PRE, _POST, _PSEUDO, _TERM = map(_phrases, (PRE, POST, PSEUDO, TERMINATORS))


@dataclass(frozen=True)
class Negation:
    cue: str
    cue_start: int
    cue_end: int
    scope_start: int  # the negated words: text[scope_start:scope_end]
    scope_end: int
    direction: str  # "pre" (negates what follows) or "post" (what precedes)


def _clause(text: str, start: int, end: int) -> tuple[int, int]:
    """The clause around [start, end): between the clause breaks on either side."""
    lo = max((m.end() for m in _BREAK.finditer(text, 0, start)), default=0)
    hi = next((m.start() for m in _BREAK.finditer(text, end)), len(text))
    return lo, hi


def _blocked(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(s < end and start < e for s, e in spans)


def negations(text: str, window: int = WINDOW) -> list[Negation]:
    """Every negation in the text, in order, with its cue and its scope (possibly empty)."""
    pseudo = [(m.start(), m.end()) for m in _PSEUDO.finditer(text)]
    terms = [(m.start(), m.end()) for m in _TERM.finditer(text)]
    out, taken = [], []
    for direction, pattern in (("post", _POST), ("pre", _PRE)):  # post first: "was ruled out"
        for m in pattern.finditer(text):
            if _blocked(pseudo + taken, m.start(), m.end()):
                continue
            taken.append((m.start(), m.end()))
            lo, hi = _clause(text, m.start(), m.end())
            if direction == "pre":
                stop = min([s for s, _ in terms if m.end() <= s < hi] + [hi])
                words = list(_WORD.finditer(text, m.end(), stop))[:window]
                scope = (words[0].start(), words[-1].end()) if words else (m.end(), m.end())
            else:
                stop = max([e for _, e in terms if lo < e <= m.start()] + [lo])
                words = list(_WORD.finditer(text, stop, m.start()))[-window:]
                scope = (words[0].start(), words[-1].end()) if words else (m.start(), m.start())
            out.append(Negation(m.group(0), m.start(), m.end(), *scope, direction))
    return sorted(out, key=lambda n: n.cue_start)


def is_negated(text: str, start: int, end: int, window: int = WINDOW) -> bool:
    """Whether a negation's scope covers any word of text[start:end]."""
    words = [(w.start(), w.end()) for w in _WORD.finditer(text, start, end)]
    return any(n.scope_start <= ws and we <= n.scope_end
               for n in negations(text, window) for ws, we in words)  # fmt: skip


def features(text: str, window: int = WINDOW) -> dict[str, float]:
    """Counts a logistic regression can weigh: cues by direction, and the share of the text's
    words inside some negation's scope (0 for a text with no words)."""
    negs = negations(text, window)
    words = [(w.start(), w.end()) for w in _WORD.finditer(text)]
    scoped = sum(any(n.scope_start <= s and e <= n.scope_end for n in negs) for s, e in words)
    return {
        "neg_cues": float(len(negs)),
        "neg_pre": float(sum(n.direction == "pre" for n in negs)),
        "neg_post": float(sum(n.direction == "post" for n in negs)),
        "neg_scoped_share": scoped / len(words) if words else 0.0,
    }
