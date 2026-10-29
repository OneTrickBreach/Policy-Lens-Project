"""Reciprocal rank fusion of BM25 and dense rankings, and how much they agree (C8.1).

RRF scores a chunk by sum(1 / (k + rank)) over the rankings it appears in, so it needs no
score calibration between BM25 and cosine similarity. k = 60, as in Cormack et al. (2009).

The agreement between the BM25-only and dense-only top k is one of the structural
confidence signals (PLAN.md §5): when two unrelated retrievers find the same passages for a
criterion, the evidence is less likely to be a retrieval accident.
"""

from collections.abc import Sequence

from policylens.retrieval.bm25 import Hit

RRF_K = 60


def rrf(*rankings: Sequence[Hit], k: int = RRF_K, limit: int | None = None) -> list[Hit]:
    """One ranking from several, best first. A Hit's score becomes its fused score. Ties keep
    the order in which chunks were first seen, ranking by ranking."""
    fused: dict[str, float] = {}
    first: dict[str, Hit] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            cid = hit.chunk.chunk_id
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (k + rank)
            first.setdefault(cid, hit)
    order = {cid: i for i, cid in enumerate(first)}
    ranked = sorted(fused, key=lambda cid: (-fused[cid], order[cid]))
    return [Hit(first[cid].chunk, fused[cid]) for cid in ranked[:limit]]


def agreement(a: Sequence[Hit], b: Sequence[Hit]) -> float:
    """Jaccard overlap of two top-k chunk sets, in [0, 1]. Two empty results agree (1.0):
    neither retriever found anything to cite."""
    x, y = {h.chunk.chunk_id for h in a}, {h.chunk.chunk_id for h in b}
    if not x and not y:
        return 1.0
    return len(x & y) / len(x | y)
