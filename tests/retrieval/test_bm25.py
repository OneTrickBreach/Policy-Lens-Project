"""BM25 against scores worked by hand."""

import math

import pytest

from policylens.retrieval import BM25Index, Chunk, tokenize

DOCS = [
    "Pt completed six weeks of physical therapy",  # 7 tokens
    "Denies saddle anesthesia",  # 3 tokens
    "Physical exam normal",  # 3 tokens
]
CHUNKS = [Chunk("note:case-0001:abc", i * 100, i * 100 + len(t), t) for i, t in enumerate(DOCS)]


def test_scores_match_the_hand_computed_values():
    # N = 3, avgdl = 13/3, k1 = 1.2, b = 0.75.
    # idf(physical) = ln(1 + (3 - 2 + 0.5) / (2 + 0.5)) = ln 1.6       = 0.470004
    # idf(therapy)  = ln(1 + (3 - 1 + 0.5) / (1 + 0.5)) = ln 2.666667  = 0.980829
    # chunk 0: norm = 1.2 * (0.25 + 0.75 * 7 / 4.333333) = 1.753846
    #          each term 2.2 / (1 + 1.753846) = 0.798883 → (0.470004 + 0.980829) * 0.798883
    # chunk 2: norm = 1.2 * (0.25 + 0.75 * 3 / 4.333333) = 0.923077
    #          0.470004 * 2.2 / 1.923077
    index = BM25Index(CHUNKS)
    assert index.idf["physical"] == pytest.approx(math.log(1.6))
    s = index.scores("physical therapy")
    assert s[0] == pytest.approx(1.159046, abs=1e-6)
    assert s[1] == 0.0
    assert s[2] == pytest.approx(0.537685, abs=1e-6)


def test_search_ranks_and_drops_zero_scores():
    hits = BM25Index(CHUNKS).search("physical therapy", k=10)
    assert [h.chunk.text for h in hits] == [DOCS[0], DOCS[2]]
    assert hits[0].score > hits[1].score


def test_search_keeps_chunk_order_on_ties_and_honors_k():
    same = [Chunk("d", i, i + 3, "pain") for i in range(4)]
    hits = BM25Index(same).search("pain", k=2)
    assert [h.chunk.start for h in hits] == [0, 1]


def test_a_repeated_query_word_counts_once():
    index = BM25Index(CHUNKS)
    assert index.scores("therapy therapy") == index.scores("therapy")


def test_idf_stays_positive_when_a_word_is_everywhere():
    chunks = [Chunk("d", i, i + 10, f"back pain {w}") for i, w in enumerate("abc")]
    assert all(v > 0 for v in BM25Index(chunks).idf.values())


def test_tokens_are_casefolded_words_and_digits():
    assert tokenize("PT x6 weeks; Denies_radiculopathy ÉTÉ") == [
        "pt",
        "x6",
        "weeks",
        "denies",
        "radiculopathy",
        "été",
    ]


def test_an_empty_index_or_query_finds_nothing():
    assert BM25Index([]).search("pain") == []
    assert BM25Index(CHUNKS).search("") == []
    assert BM25Index(CHUNKS).search("zebra") == []
