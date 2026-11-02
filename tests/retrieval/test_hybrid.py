"""Fusion, reranking and the five retrieval modes, with fake models: no GPU."""

import inspect

import pytest

from policylens.pipeline import Pipeline
from policylens.retrieval import Chunk, Hit
from policylens.retrieval.dense import EmbeddingCache
from policylens.retrieval.fuse import RRF_K, agreement, rrf
from policylens.retrieval.hybrid import MODES, HybridRetriever, query_for
from policylens.retrieval.rerank import rerank
from tests.fixtures import pipeline as fx
from tests.retrieval.test_dense import FakeEmbedder

_AT: dict[str, int] = {}


def hits(*names):
    """Hits whose chunk identity follows the name, wherever it sits in a list."""
    out = []
    for n in names:
        at = _AT.setdefault(n, 10 * len(_AT))
        out.append(Hit(Chunk("d", at, at + len(n), n), 1.0))
    return out


def test_rrf_matches_the_formula():
    a, b = hits("x", "y", "z"), hits("y", "z", "w")
    fused = {h.chunk.text: h.score for h in rrf(a, b)}
    assert fused["y"] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert fused["x"] == pytest.approx(1 / (RRF_K + 1))
    assert [h.chunk.text for h in rrf(a, b)][:2] == ["y", "z"]  # in both lists


def test_rrf_ties_keep_first_seen_order_and_limit_applies():
    a, b = hits("x"), hits("q")  # both rank 1 in one list: a tie
    assert [h.chunk.text for h in rrf(a, b)] == ["x", "q"]
    assert len(rrf(hits("a", "b", "c"), limit=2)) == 2


def test_agreement_is_jaccard_and_two_empty_lists_agree():
    assert agreement(hits("x", "y"), hits("y", "z")) == pytest.approx(1 / 3)
    assert agreement([], []) == 1.0
    assert agreement(hits("x"), []) == 0.0


class WordOverlap:
    """A fake reranker: more shared words, higher score."""

    name = "fake-reranker"

    def __init__(self):
        self.calls = 0

    def scores(self, query, texts):
        self.calls += 1
        q = set(query.lower().split())
        return [float(len(q & set(t.lower().split()))) for t in texts]


def test_rerank_orders_by_score_and_cuts_to_k():
    pool = hits("back pain", "six weeks of physical therapy", "therapy")
    top = rerank("physical therapy weeks", pool, WordOverlap(), k=2)
    assert [h.chunk.text for h in top] == ["six weeks of physical therapy", "therapy"]


@pytest.fixture
def retriever(tmp_path):
    return HybridRetriever(FakeEmbedder(), WordOverlap(), k=3, pool=6,
                           cache=EmbeddingCache(tmp_path))  # fmt: skip


@pytest.mark.parametrize("mode", MODES)
def test_every_mode_returns_k_hits_per_criterion_from_this_case_only(retriever, mode):
    case = fx.cases()[5]  # copy-forward: two documents, many chunks
    out = retriever.retrieve(case, fx.TREE, mode)
    assert set(out.hits) == {leaf.id for leaf in fx.TREE.leaves()}
    own = {d.document_id for d in case.documents}
    for found in out.hits.values():
        assert 0 < len(found) <= 3
        assert all(h.chunk.document_id in own for h in found)
    assert all(0.0 <= a <= 1.0 for a in out.agreement.values())


def test_only_the_reranked_modes_call_the_reranker(retriever):
    case = fx.cases()[0]
    for mode in ("bm25", "dense", "hybrid"):
        retriever.retrieve(case, fx.TREE, mode)
    assert retriever.reranker.calls == 0
    retriever.retrieve(case, fx.TREE, "hybrid_rerank")
    retriever.retrieve(case, fx.TREE, "hybrid_reordered")
    assert retriever.reranker.calls == 2 * len(fx.TREE.leaves())


def test_hybrid_reordered_holds_fusions_passages_in_the_rerankers_order(retriever):
    # D-039: fusion chooses the passages (the reranker's choice cost recall on Nov 1); the
    # reranker only orders them.
    case = fx.cases()[5]
    fused = retriever.retrieve(case, fx.TREE, "hybrid").hits
    ordered = retriever.retrieve(case, fx.TREE, "hybrid_reordered").hits
    for leaf in fx.TREE.leaves():
        query = query_for(leaf)
        assert {h.chunk.chunk_id for h in ordered[leaf.id]} == {
            h.chunk.chunk_id for h in fused[leaf.id]
        }
        scores = WordOverlap().scores(query, [h.chunk.text for h in ordered[leaf.id]])
        assert scores == sorted(scores, reverse=True)


def test_the_pipeline_retrieves_with_hybrid_reordered():
    assert inspect.signature(Pipeline).parameters["mode"].default == "hybrid_reordered"


def test_a_mode_without_its_model_is_an_error():
    case = fx.cases()[0]
    with pytest.raises(ValueError, match="embedder"):
        HybridRetriever().retrieve(case, fx.TREE, "hybrid")
    for mode in ("hybrid_rerank", "hybrid_reordered"):
        with pytest.raises(ValueError, match="reranker"):
            HybridRetriever(FakeEmbedder()).retrieve(case, fx.TREE, mode)
    with pytest.raises(ValueError, match="unknown"):
        HybridRetriever().retrieve(case, fx.TREE, "bm42")
    assert HybridRetriever().retrieve(case, fx.TREE, "bm25").hits  # BM25 needs nothing
