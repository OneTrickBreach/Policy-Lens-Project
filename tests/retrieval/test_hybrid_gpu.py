"""Hybrid retrieval with the real BGE-M3 and bge-reranker on the fixtures: slow, GPU only."""

import pytest

from policylens.retrieval.dense import EmbeddingCache
from policylens.retrieval.hybrid import HybridRetriever
from tests.fixtures import pipeline as fx

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def retriever(tmp_path_factory):
    pytest.importorskip("sentence_transformers")
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("needs the Track C GPU")
    from policylens.local_models import ModelMissing
    from policylens.retrieval.dense import SentenceTransformerEmbedder
    from policylens.retrieval.rerank import CrossEncoderReranker

    r = HybridRetriever(SentenceTransformerEmbedder(), CrossEncoderReranker(), k=3,
                        cache=EmbeddingCache(tmp_path_factory.mktemp("emb")))  # fmt: skip
    try:
        r.embedder.embed(["warm-up"])
        r.reranker.scores("warm-up", ["warm-up"])
    except ModelMissing as err:
        pytest.skip(str(err))
    return r


def test_the_buried_pt_sentence_is_found_in_copy_forward_text(retriever):
    case = next(c for c in fx.cases() if c.case_id == "fx-06-copy-forward")
    out = retriever.retrieve(case, fx.TREE, "hybrid_rerank")
    top = [h.chunk.text for h in out.hits[fx.CONSERVATIVE]]
    assert any("Completed five weeks of supervised physical therapy" in t for t in top)


def test_the_negated_red_flag_sentence_ranks_first_for_the_red_flag(retriever):
    case = next(c for c in fx.cases() if c.case_id == "fx-03-negated-red-flag")
    out = retriever.retrieve(case, fx.TREE, "hybrid_rerank")
    assert "saddle anesthesia" in out.hits[fx.RED][0].chunk.text
