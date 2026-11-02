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
model's probability of exactly that. v0 takes the most probable label; the operating
threshold is chosen on dev in C10.2. Stage 2 sees only the claim and the span with its
sentence, never the retriever's or extractor's reasoning (D-009). Spans that failed stage 1
stay UNCHECKED. The Inkling judge (judge.py, D-041) reads the same pairs, for card F2 only.
"""

from collections.abc import Sequence

from policylens.retrieval.chunk import units
from policylens.schemas import CriteriaTree, Document, Evidence, PARequest, SourceSpan
from policylens.verify.nli import NLIScorer

STAGE2_VERSION = "support-v0"
_VERDICT = {
    "SUPPORTS": {"entailment": "ENTAILED", "contradiction": "CONTRADICTED"},
    "REFUTES": {"contradiction": "ENTAILED", "entailment": "CONTRADICTED"},
}
_SCORE_LABEL = {"SUPPORTS": "entailment", "REFUTES": "contradiction"}


MAX_PREMISE_CHARS = 400  # about 100 tokens: far inside the NLI model's 512


def premise_for(span: SourceSpan, doc: Document, max_chars: int = MAX_PREMISE_CHARS) -> str:
    """The span with its own sentences or lines, at most `max_chars` around it: enough to read
    a fragment like "x6 weeks", and not the rest of the chart (D-009).

    Lowercase shorthand ("pt c/o lbp... denies...") has no sentence breaks the splitter sees,
    so without the cap the whole note became the premise and truncation cut the span out of
    what the model read. The span itself is always kept whole."""
    touched = [(s, e) for s, e in units(doc.text, len(doc.text) + 1)
               if s < span.end_char and e > span.start_char]  # fmt: skip
    lo = min([span.start_char, *(s for s, _ in touched)])
    hi = max([span.end_char, *(e for _, e in touched)])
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


def verify_support(
    evidence: Sequence[Evidence], tree: CriteriaTree, case: PARequest, scorer: NLIScorer
) -> list[Evidence]:
    """The same evidence, in order, with a stage-2 verdict on every stage-1-verified span."""
    claims = {leaf.id: leaf.claim for leaf in tree.leaves()}
    docs = {d.document_id: d for d in case.documents}
    todo = [i for i, e in enumerate(evidence) if e.span_verified]
    for i in todo:
        if evidence[i].criterion_id not in claims:
            raise KeyError(f"evidence for {evidence[i].criterion_id}, which isn't a leaf")
    pairs = [
        (premise_for(evidence[i].span, docs[evidence[i].span.document_id]),
         claims[evidence[i].criterion_id])
        for i in todo
    ]  # fmt: skip
    scored = dict(zip(todo, scorer.probs(pairs), strict=True)) if pairs else {}
    out = []
    for i, e in enumerate(evidence):
        if i not in scored:
            out.append(e)
            continue
        verdict, score = judge(e.stance, scored[i])
        out.append(Evidence(criterion_id=e.criterion_id, span=e.span, stance=e.stance,
                            span_verified=True, support_verdict=verdict, support_score=score,
                            verifier=scorer.name))  # fmt: skip
    return out
