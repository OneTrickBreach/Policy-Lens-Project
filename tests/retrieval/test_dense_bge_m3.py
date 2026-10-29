"""The real BGE-M3 on the GPU: slow, Track C machine only (needs scripts/fetch_models.py)."""

import pytest

from policylens.retrieval.dense import DenseIndex, EmbeddingCache
from tests.verify.test_span import doc_of, make_case

pytestmark = pytest.mark.slow

NOTE = (
    "Chief complaint: low back pain for three months.\n"
    "Pt completed six weeks of supervised physical therapy without relief.\n"
    "Denies saddle anesthesia. No bowel or bladder changes.\n"
    "Blood pressure 128/82, afebrile."
)


@pytest.fixture(scope="module")
def embedder():
    pytest.importorskip("sentence_transformers")
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("needs the Track C GPU")
    from policylens.local_models import ModelMissing
    from policylens.retrieval.dense import SentenceTransformerEmbedder

    e = SentenceTransformerEmbedder()
    try:
        e.embed(["warm-up"])
    except ModelMissing as err:
        pytest.skip(str(err))
    return e


def test_bge_m3_finds_the_conservative_care_sentence(embedder, tmp_path):
    from policylens.retrieval import chunk_document

    doc = doc_of(NOTE)
    chunks = chunk_document(doc, max_chars=80, overlap_units=0)  # one sentence per chunk
    index = DenseIndex(make_case(doc), embedder, chunks=chunks, cache=EmbeddingCache(tmp_path))
    top = index.search("The patient completed at least four weeks of conservative management.", k=1)
    assert "physical therapy" in top[0].chunk.text
    top = index.search("bowel or bladder dysfunction", k=1)
    assert "bladder" in top[0].chunk.text
    assert index.matrix.shape == (len(chunks), 1024)
