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
stay UNCHECKED. The Inkling judge (judge.py) is deferred until paying for it is decided.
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


def premise_for(span: SourceSpan, doc: Document) -> str:
    """The span with its own sentences or lines: enough context to read a fragment like
    "x6 weeks", and nothing from the rest of the chart."""
    touched = [(s, e) for s, e in units(doc.text, len(doc.text) + 1)
               if s < span.end_char and e > span.start_char]  # fmt: skip
    lo = min([span.start_char, *(s for s, _ in touched)])
    hi = max([span.end_char, *(e for _, e in touched)])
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
