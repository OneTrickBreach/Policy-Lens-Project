"""Stage 2 (C8.3): does each verified span really do what its stance says? (D-004, D-009)

For every span that passed stage 1, an NLI model reads the span (with its own sentence for
context) as the premise and the criterion's claim as the hypothesis. The verdict is judged
against the claim the stance implies (PLAN.md §7.3):

| stance   | NLI says      | verdict      | support_score      |
|----------|---------------|--------------|--------------------|
| SUPPORTS | entailment    | ENTAILED     | P(entailment)      |
| SUPPORTS | contradiction | CONTRADICTED |                    |
| REFUTES  | contradiction | ENTAILED     | P(contradiction)   |
| REFUTES  | entailment    | CONTRADICTED |                    |
| either   | neutral       | NOT_ENTAILED |                    |

So ENTAILED always means "the span does what its stance claims", and the score is the
model's probability of exactly that. It takes the most probable label; the operating
threshold is chosen on dev in C10.2. Stage 2 sees only the claim and the span with its
sentence, never the retriever's or extractor's reasoning (D-009). Spans that failed stage 1
stay UNCHECKED. The Inkling judge (judge.py, D-041) reads the same pairs, for card F2 only.

v1 (D-043): on a temporal leaf, a span holding the episode's onset under four weeks before
the request is read by code, not the model (temporal.py): the claim is false, so REFUTES is
ENTAILED and SUPPORTS is CONTRADICTED, with a score of 1 or 0.

Card F2's baseline trials (C11.1, docs/specs/f2-baseline.md) add two options. The defaults
are support-v1, which run exactly the code above, so no logged run changes:
- `template`: the hypothesis (`criteria/hypotheses.py`). "claim" is the claim; "negation"
  reads a refuting span against the steward's negation, which must be entailed; "framed" puts
  "The chart shows that " before the claim.
- `mapping`: "argmax", the table above; or "margin", where an ENTAILED verdict whose target
  probability leads the runner-up by less than MARGIN (0.2, fixed before any trial) is
  NOT_ENTAILED.
"""

from collections.abc import Sequence

from policylens.criteria import hypotheses
from policylens.retrieval.chunk import units
from policylens.schemas import (
    CriteriaTree,
    CriterionType,
    Document,
    Evidence,
    PARequest,
    SourceSpan,
)
from policylens.verify.nli import NLIScorer
from policylens.verify.temporal import too_recent

STAGE2_VERSION = "support-v1"
ONSET_CHECK = f"onset-date-check@{STAGE2_VERSION}"  # the verifier of a verdict made by code
_VERDICT = {
    "SUPPORTS": {"entailment": "ENTAILED", "contradiction": "CONTRADICTED"},
    "REFUTES": {"contradiction": "ENTAILED", "entailment": "CONTRADICTED"},
}
_SCORE_LABEL = {"SUPPORTS": "entailment", "REFUTES": "contradiction"}


TEMPLATES = hypotheses.TEMPLATES  # card F2's baseline trials; "claim" is support-v1
MAPPINGS = ("argmax", "margin")  # "argmax" is support-v1
MARGIN = 0.2  # docs/specs/f2-baseline.md: fixed before any trial, never tuned

MAX_PREMISE_CHARS = 400  # about 100 tokens: far inside the NLI model's 512
# Card F2 gives every candidate the span's sentence plus one on either side: its runs (C11.1)
# pass neighbors=F2_NEIGHBORS to every verifier. The pipeline keeps 0 until F2 chooses.
F2_NEIGHBORS = 1


def premise_for(
    span: SourceSpan, doc: Document, max_chars: int | None = None, neighbors: int = 0
) -> str:
    """The span with its own sentences or lines, plus `neighbors` more on either side, at most
    `max_chars` around it (400 per sentence of width by default): enough to read a fragment
    like "x6 weeks", and not the rest of the chart (D-009).

    Lowercase shorthand ("pt c/o lbp... denies...") has no sentence breaks the splitter sees,
    so without the cap the whole note became the premise and truncation cut the span out of
    what the model read. The span itself is always kept whole."""
    if max_chars is None:
        max_chars = MAX_PREMISE_CHARS * (1 + 2 * neighbors)
    us = units(doc.text, len(doc.text) + 1)
    touched = [i for i, (s, e) in enumerate(us) if s < span.end_char and e > span.start_char]
    if touched:
        touched = list(range(max(0, touched[0] - neighbors),
                             min(len(us), touched[-1] + neighbors + 1)))  # fmt: skip
    lo = min([span.start_char, *(us[i][0] for i in touched)])
    hi = max([span.end_char, *(us[i][1] for i in touched)])
    if hi - lo > max_chars:
        pad = max(0, (max_chars - (span.end_char - span.start_char)) // 2)
        lo, hi = max(lo, span.start_char - pad), min(hi, span.end_char + pad)
        # Cut at whitespace, never inside a word, and never inside the span.
        while 0 < lo < span.start_char and not doc.text[lo - 1].isspace():
            lo += 1
        while hi > span.end_char and hi < len(doc.text) and not doc.text[hi].isspace():
            hi -= 1
    return doc.text[lo:hi]


def judge(stance: str, probs: dict[str, float]) -> tuple[str, float]:
    """(verdict, support_score) for one span, from its NLI probabilities."""
    top = max(probs, key=probs.get)
    return _VERDICT[stance].get(top, "NOT_ENTAILED"), float(probs[_SCORE_LABEL[stance]])


def verdict(stance: str, probs: dict[str, float], *, template: str = "claim",
            mapping: str = "argmax") -> tuple[str, float]:  # fmt: skip
    """(verdict, support_score) under a hypothesis template and verdict mapping. The target is
    the label that makes the span ENTAILED (`hypotheses.target_label`), the opposite one makes
    it CONTRADICTED, and the score is the target's probability. claim and argmax give `judge`."""
    if mapping not in MAPPINGS:
        raise ValueError(f"mapping must be one of {MAPPINGS}, not {mapping!r}")
    target = hypotheses.target_label(stance, template)
    opposite = "contradiction" if target == "entailment" else "entailment"
    top = max(probs, key=probs.get)
    out = "ENTAILED" if top == target else "CONTRADICTED" if top == opposite else "NOT_ENTAILED"
    if out == "ENTAILED" and mapping == "margin":
        runner_up = max(p for label, p in probs.items() if label != target)
        if probs[target] - runner_up < MARGIN:
            out = "NOT_ENTAILED"
    return out, float(probs[target])


def onset_verdict(stance: str) -> tuple[str, float]:
    """(verdict, support_score) for a span the onset check read: the claim is false."""
    return judge(stance, {"entailment": 0.0, "neutral": 0.0, "contradiction": 1.0})


def verify_support(
    evidence: Sequence[Evidence],
    tree: CriteriaTree,
    case: PARequest,
    scorer: NLIScorer,
    *,
    neighbors: int = 0,
    template: str = "claim",
    mapping: str = "argmax",
) -> list[Evidence]:
    """The same evidence, in order, with a stage-2 verdict on every stage-1-verified span.
    `template` and `mapping` are card F2's baseline options; the defaults are support-v1."""
    if template not in TEMPLATES or mapping not in MAPPINGS:
        raise ValueError(f"template must be one of {TEMPLATES} and mapping one of {MAPPINGS}")
    v1 = template == "claim" and mapping == "argmax"
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    docs = {d.document_id: d for d in case.documents}
    todo = [i for i, e in enumerate(evidence) if e.span_verified]
    for i in todo:
        if evidence[i].criterion_id not in leaves:
            raise KeyError(f"evidence for {evidence[i].criterion_id}, which isn't a leaf")
    by_code = {
        i for i in todo
        if leaves[evidence[i].criterion_id].type == CriterionType.TEMPORAL
        and too_recent(evidence[i].span, docs[evidence[i].span.document_id], case.requested_on)
    }  # fmt: skip
    to_model = [i for i in todo if i not in by_code]

    def hypothesis(e: Evidence) -> str:
        if template == "claim":
            return leaves[e.criterion_id].claim
        return hypotheses.hypothesis(tree, e.criterion_id, e.stance, template)

    pairs = [
        (premise_for(evidence[i].span, docs[evidence[i].span.document_id], neighbors=neighbors),
         hypothesis(evidence[i]))
        for i in to_model
    ]  # fmt: skip
    scored = dict(zip(to_model, scorer.probs(pairs), strict=True)) if pairs else {}
    out = []
    for i, e in enumerate(evidence):
        if i in by_code:
            (label, score), verifier = onset_verdict(e.stance), ONSET_CHECK
        elif i in scored:
            found = (judge(e.stance, scored[i]) if v1 else
                     verdict(e.stance, scored[i], template=template, mapping=mapping))  # fmt: skip
            (label, score), verifier = found, scorer.name
        else:
            out.append(e)
            continue
        out.append(Evidence(criterion_id=e.criterion_id, span=e.span, stance=e.stance,
                            span_verified=True, support_verdict=label, support_score=score,
                            verifier=verifier))  # fmt: skip
    return out
