"""B0: a keyword and rule matcher over the criteria, with no AI (C6.2, PLAN.md §11.1).

Each leaf has a rule: regexes whose match supports or refutes it, and optionally a minimum
duration that must appear in the same sentence. A NegEx-style check flips a support match
preceded by a negation cue ("denies radiculopathy") into a refutation. The cited span is the
whole sentence or line, with its offsets. Verdicts are B0's own (D-025).

B0 is the floor we measure against: it can't read "started PT last week" as too short
unless a rule says so, and it can't tell a symptom history from a current finding.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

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

VERIFIER = f"{BASELINE_PREFIX}b0-rules-v1"
NEGATION = re.compile(
    r"\b(?:no|not|denies|denied|deny|without|negative for|absence of|free of|never|nor)\b",
    re.IGNORECASE,
)
NEGATION_WINDOW = 5  # words before the match
_WORD = re.compile(r"\S+")
_NUMBER_WORDS = {
    "zero": 0,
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
}
_DURATION = re.compile(
    rf"\b(\d+(?:\.\d+)?|{'|'.join(_NUMBER_WORDS)})[\s-]*(day|week|wk|month|mo)s?\b",
    re.IGNORECASE,
)
_WEEKS_PER = {"day": 1 / 7, "week": 1.0, "wk": 1.0, "month": 52 / 12, "mo": 52 / 12}
UNIT_MAX_CHARS = 2000  # B0 reads whole sentences


@dataclass(frozen=True)
class Rule:
    supports: tuple[str, ...]
    refutes: tuple[str, ...] = ()
    min_weeks: float | None = None  # a support counts only with a duration this long nearby
    _compiled: tuple = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        object.__setattr__(self, "_compiled", (_compile(self.supports), _compile(self.refutes)))


def _compile(patterns: Sequence[str]) -> tuple[re.Pattern, ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in patterns)


def load_rules(path: Path) -> tuple[str, dict[str, Rule]]:
    """(tree_version, rules by criterion ID) from a JSON rules file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rules = {
        cid: Rule(tuple(r["supports"]), tuple(r.get("refutes", ())), r.get("min_weeks"))
        for cid, r in data["rules"].items()
    }
    return data["tree_version"], rules


def longest_duration_weeks(text: str) -> float | None:
    """The longest stated duration in the text, in weeks ("six weeks", "3 months", "10-day")."""
    weeks = []
    for m in _DURATION.finditer(text):
        n = m.group(1).lower()
        value = float(_NUMBER_WORDS[n]) if n in _NUMBER_WORDS else float(n)
        weeks.append(value * _WEEKS_PER[m.group(2).lower()])
    return max(weeks) if weeks else None


def _negated(text: str, start: int) -> bool:
    before = _WORD.findall(text[:start])[-NEGATION_WINDOW:]
    return bool(NEGATION.search(" ".join(before)))


def _stances(rule: Rule, sentence: str) -> set[str]:
    supports, refutes = rule._compiled
    found = set()
    for pattern in supports:
        for m in pattern.finditer(sentence):
            if _negated(sentence, m.start()):
                found.add("REFUTES")
            elif (
                rule.min_weeks is None or (longest_duration_weeks(sentence) or 0) >= rule.min_weeks
            ):
                found.add("SUPPORTS")
    for pattern in refutes:
        if any(not _negated(sentence, m.start()) for m in pattern.finditer(sentence)):
            found.add("REFUTES")
    return found


def evidence_for(case: PARequest, criterion_id: str, rule: Rule) -> list[Evidence]:
    out = []
    for doc in case.documents:
        for start, end in units(doc.text, UNIT_MAX_CHARS):
            for stance in sorted(_stances(rule, doc.text[start:end])):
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
    rules: Mapping[str, Rule],
    *,
    commit: str | None = None,
    created_at: datetime | None = None,
) -> Decision:
    automatable = [
        leaf for leaf in tree.leaves() if leaf.type not in decide.aggregate.ALWAYS_ESCALATE
    ]
    if missing_rules := [leaf.id for leaf in automatable if leaf.id not in rules]:
        raise ValueError(f"B0 has no rule for {missing_rules}")
    results, status = [], {}
    for leaf in tree.leaves():
        evidence = evidence_for(case, leaf.id, rules[leaf.id]) if leaf.id in rules else []
        status[leaf.id] = decide.leaf_status(leaf, evidence)
        results.append(
            CriterionResult(criterion_id=leaf.id, status=status[leaf.id], evidence=evidence)
        )
    result, missing = decide.outcome(tree, status)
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
        ),  # fmt: skip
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
    cases: Sequence[PARequest], tree: CriteriaTree, rules: Mapping[str, Rule], **kwargs
) -> list[Decision]:
    return [decide_case(case, tree, rules, **kwargs) for case in cases]
