"""B0: a keyword and rule matcher over the criteria, with no AI (C6.2, PLAN.md §11.1).

Each leaf has a rule: regexes whose match supports or refutes it, and optionally a minimum
duration. A NegEx-style check flips a support match preceded, in the same clause, by a
negation cue ("denies radiculopathy") into a refutation. With `min_weeks`, a support match
needs a duration stated near it in the same clause: long enough supports, too short refutes
(NOT_MET, never NOT_DOCUMENTED: D-002) or, with `too_short` "ignore", says nothing (rubric v1
as Track A read it on Nov 2: care shorter than four weeks is NOT_DOCUMENTED), and none
stated says nothing. With `persisting`, a support
also needs one of those patterns in its sentence (symptoms still present). With
`onset_refutes`, a line holding the episode's onset under four weeks before the request
refutes (verify/temporal.py, D-043). The cited span is the whole sentence or line, with its
offsets. Verdicts are B0's own (D-025).

B0 is the floor we measure against. It reads "started PT last week" as saying nothing, and
it can't tell a symptom history from a current finding.
"""

import json
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from policylens import decide
from policylens.baselines import BASELINE_PREFIX, git_sha
from policylens.retrieval.chunk import units
from policylens.schemas import (
    SCHEMA_VERSION,
    ConfidenceComponents,
    CriteriaTree,
    CriterionResult,
    Decision,
    Evidence,
    MissingItem,
    PARequest,
    Provenance,
)
from policylens.verify.span import check_span
from policylens.verify.temporal import too_recent

VERIFIER = f"{BASELINE_PREFIX}b0-rules-v1"
NEGATION = re.compile(
    r"\b(?:no|not|nor|never|none|without|den(?:y|ies|ied|ying)|refused|declined|"
    r"negative for|absence of|free of)\b|\w+n't\b",
    re.IGNORECASE,
)
# A clause ends at these, so "not improved despite PT" doesn't negate the PT.
CLAUSE_END = re.compile(
    r";|\b(?:but|despite|however|although|though|except|yet|aside from)\b", re.IGNORECASE
)
NEGATION_WINDOW = 5  # words before the match
DURATION_WINDOW = 6  # words either side of the match
_WORD = re.compile(r"\S+")
_NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "fourteen": 14,
    "sixteen": 16,
    "eighteen": 18,
    "twenty": 20,
    "thirty": 30,
}
_DURATION = re.compile(
    rf"\b(\d+(?:\.\d+)?|{'|'.join(_NUMBER_WORDS)})[\s-]*(day|week|wk|month|mo|year|yr)s?\b",
    re.IGNORECASE,
)
_WEEKS_PER = {
    "day": 1 / 7,
    "week": 1.0,
    "wk": 1.0,
    "month": 52 / 12,
    "mo": 52 / 12,
    "year": 52.0,
    "yr": 52.0,
}
UNIT_MAX_CHARS = 2000  # B0 reads whole sentences


@dataclass(frozen=True)
class Rule:
    supports: tuple[str, ...]
    refutes: tuple[str, ...] = ()
    min_weeks: float | None = None  # a support needs a stated duration this long near it
    # How far back a negation cue reaches: a review-of-systems list ("denies fever, saddle
    # anesthesia, or bowel or bladder dysfunction") needs more than five words.
    negation_window: int = NEGATION_WINDOW
    # "refute": a negated support refutes. "ignore": it says nothing, for a leaf where a
    # partial denial settles nothing ("denies fever" doesn't rule out every red flag).
    on_negation: Literal["refute", "ignore"] = "refute"
    persisting: tuple[str, ...] = ()  # a support also needs one of these in its sentence
    onset_refutes: bool = False  # an episode onset under four weeks before the request refutes
    too_short: Literal["refute", "ignore"] = "refute"  # a duration under min_weeks
    _compiled: tuple = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if self.on_negation not in ("refute", "ignore"):
            raise ValueError(f"on_negation must be 'refute' or 'ignore', not {self.on_negation!r}")
        if self.too_short not in ("refute", "ignore"):
            raise ValueError(f"too_short must be 'refute' or 'ignore', not {self.too_short!r}")
        if self.negation_window < 1:
            raise ValueError("negation_window must be at least 1")
        compiled = (_compile(self.supports), _compile(self.refutes), _compile(self.persisting))
        object.__setattr__(self, "_compiled", compiled)


def _compile(patterns: Sequence[str]) -> tuple[re.Pattern, ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in patterns)


@dataclass(frozen=True)
class RuleSet:
    """Rules by criterion ID, for one version of the criteria tree."""

    tree_version: str
    rules: Mapping[str, Rule]


def load_rules(path: Path) -> RuleSet:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rules = {
        cid: Rule(
            tuple(r["supports"]),
            tuple(r.get("refutes", ())),
            r.get("min_weeks"),
            r.get("negation_window", NEGATION_WINDOW),
            r.get("on_negation", "refute"),
            tuple(r.get("persisting", ())),
            r.get("onset_refutes", False),
            r.get("too_short", "refute"),
        )
        for cid, r in data["rules"].items()
    }
    return RuleSet(data["tree_version"], rules)


def longest_duration_weeks(text: str) -> float | None:
    """The longest stated duration in the text, in weeks ("six weeks", "3 months", "1 yr")."""
    weeks = []
    for m in _DURATION.finditer(text):
        n = m.group(1).lower()
        value = float(_NUMBER_WORDS[n]) if n in _NUMBER_WORDS else float(n)
        weeks.append(value * _WEEKS_PER[m.group(2).lower()])
    return max(weeks) if weeks else None


def _clause(text: str, start: int, end: int) -> tuple[str, str]:
    """The match's clause: its text before the match, and after it."""
    begin = max((m.end() for m in CLAUSE_END.finditer(text, 0, start)), default=0)
    after = CLAUSE_END.search(text, end)
    return text[begin:start], text[end : after.start() if after else len(text)]


def _negated(text: str, start: int, end: int, window: int = NEGATION_WINDOW) -> bool:
    before, _ = _clause(text, start, end)
    return bool(NEGATION.search(" ".join(_WORD.findall(before)[-window:])))


def _duration_near(text: str, start: int, end: int) -> float | None:
    before, after = _clause(text, start, end)
    words = (
        _WORD.findall(before)[-DURATION_WINDOW:]
        + [text[start:end]]
        + _WORD.findall(after)[:DURATION_WINDOW]
    )
    return longest_duration_weeks(" ".join(words))


def _stances(rule: Rule, sentence: str) -> set[str]:
    supports, refutes, persisting = rule._compiled
    window = rule.negation_window
    persists = not persisting or any(p.search(sentence) for p in persisting)
    found = set()
    for pattern in supports:
        for m in pattern.finditer(sentence):
            if _negated(sentence, m.start(), m.end(), window):
                if rule.on_negation == "refute":
                    found.add("REFUTES")
            elif rule.min_weeks is None:
                if persists:
                    found.add("SUPPORTS")
            elif (weeks := _duration_near(sentence, m.start(), m.end())) is not None:
                if weeks < rule.min_weeks:
                    if rule.too_short == "refute":
                        found.add("REFUTES")
                elif persists:
                    found.add("SUPPORTS")
    for pattern in refutes:
        if any(
            not _negated(sentence, m.start(), m.end(), window) for m in pattern.finditer(sentence)
        ):
            found.add("REFUTES")
    return found


def evidence_for(case: PARequest, criterion_id: str, rule: Rule) -> list[Evidence]:
    out = []
    for doc in case.documents:
        for start, end in units(doc.text, UNIT_MAX_CHARS):
            stances = _stances(rule, doc.text[start:end])
            if rule.onset_refutes and too_recent(doc.span(start, end), doc, case.requested_on):
                stances.add("REFUTES")
            for stance in sorted(stances):
                span = doc.span(start, end)
                verified = check_span(span, case.documents) is None
                out.append(
                    Evidence(
                        criterion_id=criterion_id,
                        span=span,
                        stance=stance,
                        span_verified=verified,
                        support_verdict="ENTAILED" if verified else "UNCHECKED",
                        support_score=1.0 if verified else None,
                        verifier=VERIFIER if verified else None,
                    )
                )
    return out


def decide_case(
    case: PARequest,
    tree: CriteriaTree,
    ruleset: RuleSet,
    *,
    red_flags: Collection[str],
    commit: str | None = None,
    created_at: datetime | None = None,
) -> Decision:
    if ruleset.tree_version != tree.tree_version:
        raise ValueError(f"B0 rules are for tree {ruleset.tree_version}, not {tree.tree_version}")
    rules = ruleset.rules
    automatable = [
        leaf for leaf in tree.leaves() if leaf.type not in decide.aggregate.ALWAYS_ESCALATE
    ]
    if missing_rules := [leaf.id for leaf in automatable if leaf.id not in rules]:
        raise ValueError(f"B0 has no rule for {missing_rules}")
    results = []
    for leaf in tree.leaves():
        evidence = evidence_for(case, leaf.id, rules[leaf.id]) if leaf.id in rules else []
        status = decide.leaf_status(leaf, evidence)
        results.append(CriterionResult(criterion_id=leaf.id, status=status, evidence=evidence))
    result, missing = decide.outcome(tree, results, red_flags=red_flags)
    typed = len(automatable) / len(tree.leaves())
    spans = [e for r in results for e in r.evidence]
    return Decision(
        case_id=case.case_id,
        outcome=result,
        criterion_results=results,
        confidence=typed,
        confidence_components=ConfidenceComponents(
            typed_fraction=typed,
            retrieval_agreement=1.0,  # one deterministic matcher: nothing to disagree with
            self_consistency=1.0,
            all_spans_verified=all(e.span_verified for e in spans),
            min_support_score=min(
                (e.support_score for e in spans if e.support_score is not None), default=None
            ),
        ),
        missing_documentation=[
            MissingItem(criterion_id=cid, description=f"Records showing: {tree.node(cid).claim}")
            for cid in missing
        ],
        provenance=Provenance(
            schema_version=SCHEMA_VERSION,
            tree_version=tree.tree_version,
            tree_sha256=decide.tree_sha256(tree),
            git_sha=commit or git_sha(),
            models={"b0": VERIFIER},
            prompt_versions={},
            created_at=created_at or datetime.now(UTC),
        ),
    )


def run(
    cases: Sequence[PARequest], tree: CriteriaTree, ruleset: RuleSet, **kwargs
) -> list[Decision]:
    return [decide_case(case, tree, ruleset, **kwargs) for case in cases]
