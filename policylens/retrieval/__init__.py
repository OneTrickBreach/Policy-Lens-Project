"""Per-case retrieval (PLAN.md §5 ①): chunks with offsets, BM25 and BGE-M3 dense search.

Fusion and reranking (fuse.py, rerank.py) come in C8.1. Retrieval never crosses cases: each
index is built from one PARequest's documents.
"""

from policylens.retrieval.bm25 import BM25Index, Hit, tokenize
from policylens.retrieval.chunk import Chunk, chunk_case, chunk_document, chunker_version

__all__ = [
    "BM25Index",
    "Chunk",
    "Hit",
    "chunk_case",
    "chunk_document",
    "chunker_version",
    "tokenize",
]
