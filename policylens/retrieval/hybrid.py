"""Per-criterion retrieval for one case, in the four modes the C8.4 ablation compares (C8.1).

- "bm25":          BM25 top k (what B1 uses).
- "dense":         BGE-M3 top k.
- "hybrid":        reciprocal rank fusion of BM25 and dense, top k.
- "hybrid_rerank": fusion's top `pool`, reranked by bge-reranker-v2-m3, top k.
- "hybrid_reordered": fusion's top k, in bge-reranker-v2-m3's order (PolicyLens, D-039). The
  reranker orders the passages the model sees; fusion chooses them, because at k=5 and k=7
  the reranker's choice cost recall in the C8.4 ablation (Nov 1).

Every mode also reports, per criterion, how much the BM25-only and dense-only top k agree
(a structural confidence signal, PLAN.md §5). Retrieval never crosses cases.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from policylens.retrieval.bm25 import BM25Index, Hit
from policylens.retrieval.chunk import Chunk, chunk_case
from policylens.retrieval.dense import DenseIndex, Embedder, EmbeddingCache
from policylens.retrieval.fuse import agreement, rrf
from policylens.retrieval.rerank import Reranker, rerank
from policylens.schemas import CriteriaTree, Criterion, PARequest

MODES = ("bm25", "dense", "hybrid", "hybrid_rerank", "hybrid_reordered")
RERANKED = ("hybrid_rerank", "hybrid_reordered")
TOP_K = 5
POOL = 20  # fused candidates the reranker sees


def query_for(leaf: Criterion) -> str:
    """The retrieval query for a leaf: its claim, then its policy wording."""
    return f"{leaf.claim} {leaf.text}"


@dataclass
class Retrieved:
    hits: dict[str, list[Hit]]  # criterion ID -> top k, best first
    agreement: dict[str, float]  # criterion ID -> BM25 vs dense Jaccard at k
    mode: str


class HybridRetriever:
    def __init__(
        self,
        embedder: Embedder | None = None,
        reranker: Reranker | None = None,
        *,
        k: int = TOP_K,
        pool: int = POOL,
        cache: EmbeddingCache | None = None,
    ):
        self.embedder, self.reranker = embedder, reranker
        self.k, self.pool, self.cache = k, pool, cache

    @property
    def name(self) -> str:
        parts = [f"k={self.k}", f"pool={self.pool}"]
        parts += [self.embedder.name] if self.embedder else []
        parts += [self.reranker.name] if self.reranker else []
        return " ".join(parts)

    def retrieve(
        self, case: PARequest, tree: CriteriaTree, mode: str = "hybrid_reordered"
    ) -> Retrieved:
        if mode not in MODES:
            raise ValueError(f"unknown retrieval mode {mode!r}; the modes are {MODES}")
        if mode != "bm25" and self.embedder is None:
            raise ValueError(f"mode {mode!r} needs an embedder")
        if mode in RERANKED and self.reranker is None:
            raise ValueError(f"mode {mode!r} needs a reranker")
        chunks: Sequence[Chunk] = chunk_case(case)
        bm25 = BM25Index(chunks)
        dense = (
            DenseIndex(case, self.embedder, chunks=chunks, cache=self.cache)
            if self.embedder
            else None
        )
        hits, agree = {}, {}
        for leaf in tree.leaves():
            query = query_for(leaf)
            depth = max(self.k, self.pool)
            by_bm25 = bm25.search(query, depth)
            by_dense = dense.search(query, depth) if dense else []
            agree[leaf.id] = agreement(by_bm25[: self.k], by_dense[: self.k]) if dense else 0.0
            if mode == "bm25":
                hits[leaf.id] = by_bm25[: self.k]
            elif mode == "dense":
                hits[leaf.id] = by_dense[: self.k]
            elif mode == "hybrid":
                hits[leaf.id] = rrf(by_bm25, by_dense, limit=self.k)
            elif mode == "hybrid_reordered":
                fused = rrf(by_bm25, by_dense, limit=self.k)
                hits[leaf.id] = rerank(query, fused, self.reranker, self.k)
            else:
                fused = rrf(by_bm25, by_dense, limit=self.pool)
                hits[leaf.id] = rerank(query, fused, self.reranker, self.k)
        return Retrieved(hits, agree, mode)
