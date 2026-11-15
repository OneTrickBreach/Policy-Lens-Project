"""C10.3: the fine-tuned verifier's (premise, claim) pairs, from the fixed B9.2 silver labels.

Card F2, field 4. Stage 2 asks one question of a span: does it entail its leaf's claim,
contradict it, or neither? The stance only decides which answer counts as ENTAILED
(`verify/support.py`), so a pair's label is NLI's, read off the silver support label:

| silver stance | silver support | NLI label     |
|---------------|----------------|---------------|
| SUPPORTS      | ENTAILED       | entailment    |
| SUPPORTS      | CONTRADICTED   | contradiction |
| REFUTES       | ENTAILED       | contradiction |
| REFUTES       | CONTRADICTED   | entailment    |
| either        | NOT_ENTAILED   | neutral       |

Card F2 also writes each planted span "CONTRADICTED with the opposite stance": that is the
same (premise, claim) pair read through the other row of the table, so it adds nothing here.

- **The premise** is `premise_for`, at the pipeline's context width, exactly what stage 2 sends
  the model. The hypothesis is the leaf's claim.
- **The onset check's spans are left out.** On a temporal leaf, a span holding the episode's
  onset under four weeks before the request is read by code, never by the model (D-043).
- **Hard negatives** (card F2: "a sample mined by retrieval from the same cases"): per case
  and leaf with a silver span, BM25 (the retriever's lexical half, with the retriever's query)
  ranks the case's sentences and lines, and one of the top ones that no silver span of that
  leaf touches is drawn as `neutral`. A sentence whose text holds, or sits inside, any of
  the leaf's silver quotes is skipped too: notes copy history forward, so the same support
  can sit unlabeled in a second note.
- **Duplicates.** One (premise, claim) pair is kept once. If its labels disagree, it's dropped
  and counted.

Splits come from the partition files, never from pairs: train pairs from the train partition,
selection pairs from validation, and dev-test is never read here (D-042). The partitions'
near-miss and negation templates are disjoint (B8.2), so validation measures phrasings
training never saw.
"""

import random
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from policylens.retrieval.bm25 import BM25Index
from policylens.retrieval.chunk import Chunk, units
from policylens.retrieval.hybrid import query_for
from policylens.schemas import CriteriaTree, CriterionType, GoldLabel, PARequest
from policylens.verify.nli import LABELS
from policylens.verify.support import premise_for
from policylens.verify.temporal import too_recent

DATA_VERSION = "verifier-data-v1"
_NLI = {
    ("SUPPORTS", "ENTAILED"): "entailment",
    ("SUPPORTS", "CONTRADICTED"): "contradiction",
    ("REFUTES", "ENTAILED"): "contradiction",
    ("REFUTES", "CONTRADICTED"): "entailment",
}
HARD_NEGATIVE_POOL = 5  # the top BM25 sentences a hard negative is drawn from


@dataclass(frozen=True)
class Pair:
    case_id: str
    criterion_id: str
    premise: str
    hypothesis: str
    label: str  # entailment | neutral | contradiction
    source: str  # silver | hard_negative

    def __post_init__(self):
        if self.label not in LABELS:
            raise ValueError(f"label {self.label!r} isn't one of {LABELS}")


def nli_label(stance: str, support: str) -> str:
    return _NLI.get((stance, support), "neutral")


def _onset_read_by_code(leaf, span, doc, case: PARequest) -> bool:
    return leaf.type == CriterionType.TEMPORAL and too_recent(span, doc, case.requested_on)


def silver_pairs(
    cases: Sequence[PARequest], labels: Iterable[GoldLabel], tree: CriteriaTree, *,
    neighbors: int = 0,
) -> tuple[list[Pair], Counter]:  # fmt: skip
    """One pair per silver span of `cases` (other cases' labels are ignored), deduplicated."""
    by_case = {c.case_id: c for c in cases}
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    counts: Counter = Counter()
    out = []
    for g in labels:
        case = by_case.get(g.case_id)
        if case is None:
            continue
        leaf, docs = leaves[g.criterion_id], {d.document_id: d for d in case.documents}
        for e in g.evidence:
            doc = docs[e.span.document_id]
            if _onset_read_by_code(leaf, e.span, doc, case):
                counts["onset_check_skipped"] += 1
                continue
            out.append(Pair(case.case_id, leaf.id, premise_for(e.span, doc, neighbors=neighbors),
                            leaf.claim, nli_label(e.stance, e.support), "silver"))  # fmt: skip
    pairs, dropped = dedupe(out)
    counts["conflicting_dropped"] += dropped
    counts["duplicates_merged"] += len(out) - len(pairs) - dropped
    return pairs, counts


def dedupe(pairs: Sequence[Pair]) -> tuple[list[Pair], int]:
    """Each (premise, hypothesis) once, in first-seen order; a pair whose labels disagree is
    dropped. Returns the kept pairs and how many input pairs were dropped as conflicting."""
    labels: dict[tuple[str, str], set[str]] = {}
    first: dict[tuple[str, str], Pair] = {}
    for p in pairs:
        k = (p.premise, p.hypothesis)
        labels.setdefault(k, set()).add(p.label)
        first.setdefault(k, p)
    kept = [p for k, p in first.items() if len(labels[k]) == 1]
    conflicting = {k for k, ls in labels.items() if len(ls) > 1}
    return kept, sum((p.premise, p.hypothesis) in conflicting for p in pairs)


def hard_negatives(
    cases: Sequence[PARequest], labels: Iterable[GoldLabel], tree: CriteriaTree, *,
    seed: int, per_leaf: int = 1, pool: int = HARD_NEGATIVE_POOL, neighbors: int = 0,
) -> list[Pair]:  # fmt: skip
    """`per_leaf` neutral pairs per (case, leaf) that has a silver span, drawn with `seed`
    from the leaf's top `pool` BM25 sentences that no silver quote of the leaf touches."""
    rng = random.Random(seed)
    by_case = {c.case_id: c for c in cases}
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    spans: dict[tuple[str, str], list] = {}
    for g in labels:
        if g.case_id in by_case and g.evidence:
            spans.setdefault((g.case_id, g.criterion_id), []).extend(e.span for e in g.evidence)
    out = []
    for (case_id, cid), taken in sorted(spans.items()):
        case, leaf = by_case[case_id], leaves[cid]
        docs = {d.document_id: d for d in case.documents}
        quotes = [s.quote for s in taken]
        sentences = [Chunk(d.document_id, s, e, d.text[s:e])
                     for d in case.documents for s, e in units(d.text)]  # fmt: skip
        index = BM25Index(sentences)
        free = []
        for hit in index.search(query_for(leaf), k=len(sentences)):
            c = hit.chunk
            touched = any(s.document_id == c.document_id and s.start_char < c.end
                          and c.start < s.end_char for s in taken)  # fmt: skip
            same_text = any(q in c.text or c.text in q for q in quotes)
            span = docs[c.document_id].span(c.start, c.end)
            if touched or same_text or _onset_read_by_code(leaf, span, docs[c.document_id], case):
                continue
            free.append((c, span))
            if len(free) == pool:
                break
        for c, span in rng.sample(free, min(per_leaf, len(free))):
            out.append(Pair(case_id, cid, premise_for(span, docs[c.document_id],
                                                      neighbors=neighbors),
                            leaf.claim, "neutral", "hard_negative"))  # fmt: skip
    return out


def training_pairs(
    cases: Sequence[PARequest], labels: Sequence[GoldLabel], tree: CriteriaTree, *, seed: int,
    neighbors: int = 0, per_leaf: int = 1,
) -> tuple[list[Pair], Counter]:  # fmt: skip
    """Silver pairs plus hard negatives, deduplicated against each other (a hard negative that
    repeats a silver premise is dropped, never relabeled)."""
    silver, counts = silver_pairs(cases, labels, tree, neighbors=neighbors)
    seen = {(p.premise, p.hypothesis) for p in silver}
    negatives = [p for p in hard_negatives(cases, labels, tree, seed=seed, per_leaf=per_leaf,
                                           neighbors=neighbors)
                 if (p.premise, p.hypothesis) not in seen]  # fmt: skip
    negatives, _ = dedupe(negatives)
    counts["hard_negatives"] = len(negatives)
    counts.update(f"label_{p.label}" for p in [*silver, *negatives])
    return [*silver, *negatives], counts
