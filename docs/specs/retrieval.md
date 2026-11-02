# Retrieval (C6.1)

`policylens/retrieval/` finds, for each criterion, the passages of **this patient's** chart worth sending to span extraction (PLAN.md §5 ①). Every index is built from one `PARequest`; nothing searches across cases.

```python
from policylens.retrieval import BM25Index, chunk_case
from policylens.retrieval.dense import DenseIndex, SentenceTransformerEmbedder

chunks = chunk_case(case)
bm25 = BM25Index(chunks).search(criterion.claim, k=8)  # [Hit(chunk, score), ...]
dense = DenseIndex(case, SentenceTransformerEmbedder(), chunks=chunks).search(criterion.claim, k=8)
```

## Chunks (`chunk.py`)

- **Units.** A unit is a sentence or a line. Units end at line breaks, and at `.`, `!` or `?` followed by whitespace and a capital, digit, quote or bracket. Whitespace is trimmed. An abbreviation such as "Dr. Lee" may split a sentence; packing puts it back together.
- **Packing.** Units are packed into windows of at most 600 characters (about 150 tokens, which fits the reranker and stage 2's context). Each window overlaps the next by one unit, where the next window has room for it. A window that would sit wholly inside the previous chunk is skipped, so no words are counted twice in BM25. A unit longer than 600 characters is cut at whitespace.
- **Offsets.** `chunk.text == document.text[chunk.start:chunk.end]` by construction, so a retrieved passage maps straight back to a span (D-016).
- **Coverage.** Every non-whitespace character of every document lands in at least one chunk. A fact retrieval can't see is a fact extraction can't cite.
- Both properties are hypothesis-tested on any text a `Document` can hold, at any window size.
- **Version.** `chunker_version()` (`chunk-v1-600-1`) names the settings. Embedding cache keys don't depend on it: they hash the exact offsets.

## BM25 (`bm25.py`)

- **Ranking.** Okapi BM25 with k1 = 1.2 and b = 0.75. Tokens are case-folded runs of letters and digits in any script. A repeated query word counts once.
- **IDF.** Lucene's, `log(1 + (N − df + 0.5) / (df + 0.5))`. The classic formula goes negative for words found in more than half the chunks. That happens all the time in a corpus of a few dozen chunks, and those are often the words a criterion is about.
- **Results.** Only positive scores are returned. Ties keep chunk order, so runs are deterministic.
- Pure Python. The tests check the scores against values worked by hand.

## Dense (`dense.py`)

- **Model.** BGE-M3 dense vectors through sentence-transformers: bf16 on the GPU, length-normalized, cosine similarity. No instruction prefix: BGE-M3 doesn't use one.
- **Embedding cache.** Embeddings are cached in `.cache/embeddings/`, one `.npy` per (embedder name, document SHA-256, exact chunk offsets).
  - The embedder name includes the model revision, maximum sequence length and precision (bf16 on the GPU, fp32 on the CPU). So a new model, a new chunker, an edited note or a CPU run can never reuse stale vectors.
  - A missing, empty or torn file is a miss.
  - Query vectors aren't cached.
- **Loading.** The model loads only on the first cache miss. Tests use a small fake embedder, so CI downloads nothing.

## Hybrid retrieval (C8.1: `fuse.py`, `rerank.py`, `hybrid.py`)

`HybridRetriever(embedder, reranker, k=5, pool=20).retrieve(case, tree, mode)` returns, per criterion, the top k chunks plus how much the BM25-only and dense-only top k agree. The query is the leaf's claim followed by its policy wording, the same query B1 uses.

| Mode | What it does |
|---|---|
| `bm25` | BM25 top k, as B1 does |
| `dense` | BGE-M3 top k |
| `hybrid` | reciprocal rank fusion (RRF) of BM25 and dense, top k |
| `hybrid_rerank` | RRF's top 20, reranked by bge-reranker-v2-m3, top k |
| `hybrid_reordered` | RRF's top k, in bge-reranker-v2-m3's order. This is what PolicyLens uses (D-039): fusion chooses the passages, the reranker orders them |

- **RRF.** A chunk scores Σ 1/(60 + rank) over the rankings it appears in. That needs no calibration between BM25 scores and cosine similarities.
- **The reranker orders, never thresholds.** It returns raw logits, used only to sort. The C5.5 smoke test showed its sigmoid scores are near zero even for true supports, while its order is right.
- **Agreement** is the Jaccard overlap of the BM25-only and dense-only top k. Two empty results agree, at 1.0. It is the `retrieval_agreement` input to structural confidence (§5).
- **The C8.4 ablation** compares the four modes on gold-span recall@k: `scripts/retrieval_ablation.py`.
  - **First run** (Nov 1, `evals/results/2026-11-01-retrieval-ablation-v1-silver-train-validation`): silver spans on 160 train and validation cases, tree v1.
  - Recall@5: `bm25` 0.86, `dense` 0.79, `hybrid` 0.86, `hybrid_rerank` 0.72. The reranker loses recall on the red flags and C15 (`docs/status/C7.3-baseline-gate.md`).
  - Recall@7 (`…-k7`): `bm25` 0.91, `dense` 0.84, `hybrid` 0.91, `hybrid_rerank` 0.80. Only C2 gains from the reranker.
  - **So the reranker now only orders** (`hybrid_reordered`, D-039, accepted Nov 2). The contract's specification names the reranker, so taking it out would need an amendment.
  - **Cut against order** (Nov 2, `…-ordered` and `…-ordered-k7`, all five modes): `hybrid_reordered` gets 0.86 at 5 and 0.91 at 7, `hybrid`'s recall on every criterion. The per-criterion table is in `docs/status/C7.3-baseline-gate.md`.
  - **On the pipeline** it lifted silver spans recalled on the 40 silver validation cases from 0.40 to 0.49 (`evals/results/2026-11-02-pipeline-v1-validation-silver-reordered`).
