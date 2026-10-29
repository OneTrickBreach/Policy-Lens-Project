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


def test_in_a_long_note_the_pt_chunk_ranks_first_among_many(retriever):
    # Review: the fixture notes are one chunk each, so a "ranks first" test there can't fail.
    from tests.verify.test_span import doc_of, make_case

    filler = [
        "Blood pressure 128/82, pulse 72, afebrile.", "Lungs clear to auscultation.",
        "Abdomen soft and non-tender.", "Skin warm and dry without rash.",
        "Mood and affect appropriate.", "Gait steady, uses no assistive device.",
        "Medication list reviewed and reconciled.", "Influenza vaccine given today.",
        "Discussed sleep hygiene and screen time.", "Diet reviewed with dietitian handout.",
    ]  # fmt: skip
    body = " ".join(filler * 3)
    key = "Completed seven weeks of supervised physical therapy without relief."
    note = body + " " + key + " " + body
    case = make_case(doc_of(note))
    out = retriever.retrieve(case, fx.TREE, "hybrid_rerank")
    assert len({h.chunk.chunk_id for h in out.hits[fx.CONSERVATIVE]}) == 3  # many to choose from
    assert key in out.hits[fx.CONSERVATIVE][0].chunk.text
