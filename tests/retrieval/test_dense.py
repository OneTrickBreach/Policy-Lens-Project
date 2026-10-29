"""Dense retrieval and its embedding cache, with a fake embedder: no model, no GPU."""

import hashlib

import numpy as np
import pytest

from policylens.retrieval import chunk_case, chunk_document
from policylens.retrieval.dense import DenseIndex, EmbeddingCache
from tests.verify.test_span import doc_of, make_case


class FakeEmbedder:
    """Hashed bag of words: texts that share words point the same way."""

    def __init__(self, name="fake-v1", dim=64):
        self.name, self.dim, self.calls = name, dim, []

    def embed(self, texts):
        self.calls.append(list(texts))
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in text.lower().split():
                word = word.strip(".,!?")
                out[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dim] += 1
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


NOTE = "Pt completed six weeks of physical therapy. Denies saddle anesthesia."
PT_NOTE = "Physical therapy discharge summary.\nGoals met after six weeks."


@pytest.fixture
def case():
    return make_case(doc_of(NOTE), doc_of(PT_NOTE))


def test_search_ranks_by_cosine_similarity(case, tmp_path):
    index = DenseIndex(case, FakeEmbedder(), cache=EmbeddingCache(tmp_path))
    hits = index.search("saddle anesthesia", k=2)
    assert "saddle anesthesia" in hits[0].chunk.text
    assert hits[0].score >= hits[1].score
    assert len(index.matrix) == len(index.chunks)


def test_embeddings_are_cached_per_document(case, tmp_path):
    cache = EmbeddingCache(tmp_path)
    first = FakeEmbedder()
    DenseIndex(case, first, cache=cache)
    assert len(first.calls) == 2  # one batch per document
    again = FakeEmbedder()
    index = DenseIndex(case, again, cache=cache)
    assert again.calls == []
    index.search("therapy")
    assert len(again.calls) == 1  # the query only


def test_another_model_or_other_chunks_never_reuse_vectors(case, tmp_path):
    cache = EmbeddingCache(tmp_path)
    DenseIndex(case, FakeEmbedder("fake-v1"), cache=cache)
    other = FakeEmbedder("fake-v2")
    DenseIndex(case, other, cache=cache)
    assert len(other.calls) == 2
    smaller = FakeEmbedder("fake-v1")
    chunks = [c for d in case.documents for c in chunk_document(d, max_chars=30)]
    DenseIndex(case, smaller, chunks=chunks, cache=cache)
    assert len(smaller.calls) == 2


@pytest.mark.parametrize("damage", [b"torn", b""])  # review: an empty file raised EOFError
def test_a_torn_or_empty_cache_file_is_a_miss(case, tmp_path, damage):
    cache = EmbeddingCache(tmp_path)
    DenseIndex(case, FakeEmbedder(), cache=cache)
    for f in tmp_path.rglob("*.npy"):
        f.write_bytes(damage)
    again = FakeEmbedder()
    DenseIndex(case, again, cache=cache)
    assert len(again.calls) == 2


def test_rows_follow_the_chunk_order_even_when_documents_interleave(case, tmp_path):
    chunks = chunk_case(case)
    shuffled = [chunks[-1], *chunks[:-1]]
    index = DenseIndex(case, FakeEmbedder(), chunks=shuffled, cache=EmbeddingCache(tmp_path))
    direct = FakeEmbedder().embed([c.text for c in shuffled])
    assert np.allclose(index.matrix, direct)


def test_a_chunk_from_another_case_is_refused(case, tmp_path):
    stranger = chunk_case(
        make_case(doc_of("Someone else's note.", "case-0002"), case_id="case-0002")
    )
    with pytest.raises(KeyError):
        DenseIndex(case, FakeEmbedder(), chunks=stranger, cache=EmbeddingCache(tmp_path))


def test_an_empty_query_finds_nothing(case, tmp_path):
    index = DenseIndex(case, FakeEmbedder(), cache=EmbeddingCache(tmp_path))
    assert index.search("   ") == []
