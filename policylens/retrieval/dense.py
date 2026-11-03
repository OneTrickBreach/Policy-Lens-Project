"""Dense retrieval over one case's chunks with BGE-M3 (C6.1).

Embeddings are cached on disk per document. The key hashes the embedder's name, the
document's SHA-256 and the exact chunk offsets, so a changed chunker or a changed note can
never return stale vectors. The model itself loads only when something needs embedding:
tests pass a small fake embedder, and CI never downloads weights.
"""

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np

from policylens import local_models
from policylens.config import EMBEDDING_CACHE_DIR
from policylens.retrieval.bm25 import Hit
from policylens.retrieval.chunk import Chunk, chunk_case
from policylens.schemas import PARequest


class Embedder(Protocol):
    name: str  # identifies the model and anything that changes its vectors

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """(len(texts), dim) float32 rows, each of unit length."""
        ...


class SentenceTransformerEmbedder:
    """BGE-M3's dense vectors through sentence-transformers, bf16 on the GPU.

    Loads the pinned snapshot from local_models (role "embedder") and never downloads."""

    def __init__(
        self,
        role: str = "embedder",
        *,
        device: str | None = None,
        batch_size: int = 16,
        max_seq_length: int = 1024,
    ):
        import torch

        m = local_models.MODELS[role]
        self.role = role
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.dtype = torch.bfloat16 if self.device.startswith("cuda") else torch.float32
        self.batch_size, self.max_seq_length = batch_size, max_seq_length
        # Everything that changes the vectors: model, revision, length limit, precision.
        precision = str(self.dtype).removeprefix("torch.")
        self.name = f"{m.repo}@{m.revision[:12]}:{max_seq_length}:{precision}"
        self._model = None

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(
                str(local_models.path(self.role)),
                device=self.device,
                model_kwargs={"dtype": self.dtype},
            )
            self._model.max_seq_length = self.max_seq_length
        return self._model

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        vectors = self._load().encode(
            list(texts),
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)


class EmbeddingCache:
    """One .npy file per (embedder, document, chunk offsets), written atomically."""

    def __init__(self, root: Path = EMBEDDING_CACHE_DIR):
        self.root = Path(root)

    @staticmethod
    def key(embedder_name: str, document_sha256: str, chunks: Sequence[Chunk]) -> str:
        material = {
            "embedder": embedder_name,
            "document_sha256": document_sha256,
            "offsets": [[c.start, c.end] for c in chunks],
        }
        return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()

    def path(self, embedder_name: str, key: str) -> Path:
        slug = re.sub(r"[^A-Za-z0-9._-]+", "_", embedder_name)
        return self.root / slug / key[:2] / f"{key}.npy"

    def get(self, embedder_name: str, key: str, rows: int) -> np.ndarray | None:
        try:
            array = np.load(self.path(embedder_name, key), allow_pickle=False)
        except (FileNotFoundError, ValueError, OSError, EOFError):
            return None  # missing, empty or torn: a miss, and the next put replaces it
        return array if array.ndim == 2 and array.shape[0] == rows else None

    def put(self, embedder_name: str, key: str, array: np.ndarray) -> None:
        path = self.path(embedder_name, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                np.save(f, np.asarray(array, dtype=np.float32), allow_pickle=False)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise


class DenseIndex:
    def __init__(
        self,
        case: PARequest,
        embedder: Embedder,
        *,
        chunks: Sequence[Chunk] | None = None,
        cache: EmbeddingCache | None = None,
    ):
        self.embedder = embedder
        self.cache = cache if cache is not None else EmbeddingCache()
        self.chunks = list(chunk_case(case) if chunks is None else chunks)
        by_doc: dict[str, list[Chunk]] = {}
        for c in self.chunks:
            by_doc.setdefault(c.document_id, []).append(c)
        vector_of = {}
        for doc_id, cs in by_doc.items():
            for c, v in zip(cs, self._embed_document(case, doc_id, cs), strict=True):
                vector_of[c] = v
        # One row per chunk, in self.chunks order (which may interleave documents).
        self.matrix = (
            np.vstack([vector_of[c] for c in self.chunks])
            if self.chunks
            else np.zeros((0, 0), dtype=np.float32)
        )

    def _embed_document(self, case: PARequest, doc_id: str, chunks: list[Chunk]) -> np.ndarray:
        doc = case.document(doc_id)  # KeyError for a chunk from another case
        key = EmbeddingCache.key(self.embedder.name, doc.sha256, chunks)
        cached = self.cache.get(self.embedder.name, key, len(chunks))
        if cached is not None:
            return cached
        for c in chunks:
            if doc.text[c.start : c.end] != c.text:
                raise ValueError(f"chunk {c.chunk_id} doesn't match its document's text")
        vectors = self.embedder.embed([c.text for c in chunks])
        if vectors.shape[0] != len(chunks):
            raise ValueError(f"{self.embedder.name} returned {vectors.shape[0]} vectors")
        self.cache.put(self.embedder.name, key, vectors)
        return np.asarray(vectors, dtype=np.float32)

    def scores(self, query: str) -> list[float]:
        """Cosine similarity of each chunk to the query, in chunk order.

        Computed in float64 and rounded to 9 places, so every machine ranks the chunks the
        same way (D-046): float32 BLAS kernels differ in their last bits, and validation has
        chunks whose float32 scores are one unit in the last place apart. The order is the
        float32 order on all 80 validation cases (Nov 3)."""
        if not self.chunks or not query.strip():
            return [0.0] * len(self.chunks)
        q = np.asarray(self.embedder.embed([query])[0], dtype=np.float64)
        return [round(float(s), 9) for s in self.matrix.astype(np.float64) @ q]

    def search(self, query: str, k: int = 10) -> list[Hit]:
        """The k most similar chunks, best first; ties keep chunk order."""
        if not query.strip():
            return []
        scored = sorted(enumerate(self.scores(query)), key=lambda iv: (-iv[1], iv[0]))
        return [Hit(self.chunks[i], s) for i, s in scored[:k]]
