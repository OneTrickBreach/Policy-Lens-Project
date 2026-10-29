"""Rerank fused candidates with bge-reranker-v2-m3 (C8.1).

The reranker orders passages; its scores are never thresholds. The C5.5 smoke test showed
why: with a claim as the query, its sigmoid scores sat below 0.01 even for a true support,
while the order (support > near-miss > unrelated) was right every time
(docs/specs/local-models.md). So scores here are raw logits, used only to sort.
"""

from collections.abc import Sequence
from typing import Protocol

from policylens import local_models
from policylens.retrieval.bm25 import Hit


class Reranker(Protocol):
    name: str

    def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        """One relevance score per text; only their order matters."""
        ...


class CrossEncoderReranker:
    """The pinned bge-reranker-v2-m3, bf16 on the GPU, raw logits. Never downloads."""

    def __init__(self, role: str = "reranker", *, device: str | None = None, batch_size: int = 16):
        import torch

        m = local_models.MODELS[role]
        self.role, self.batch_size = role, batch_size
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.dtype = torch.bfloat16 if self.device.startswith("cuda") else torch.float32
        self.name = f"{m.repo}@{m.revision[:12]}"
        self._model = None

    def _load(self):
        if self._model is None:
            import torch
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(
                str(local_models.path(self.role)),
                device=self.device,
                model_kwargs={"dtype": self.dtype},
                activation_fn=torch.nn.Identity(),
            )
        return self._model

    def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        out = self._load().predict([(query, t) for t in texts], batch_size=self.batch_size,
                                   show_progress_bar=False)  # fmt: skip
        return [float(x) for x in out]


def rerank(query: str, hits: Sequence[Hit], reranker: Reranker, k: int) -> list[Hit]:
    """The top k of `hits` by reranker score, best first; ties keep their input order."""
    hits = list(hits)
    scores = reranker.scores(query, [h.chunk.text for h in hits])
    order = sorted(range(len(hits)), key=lambda i: (-scores[i], i))
    return [Hit(hits[i].chunk, scores[i]) for i in order[:k]]
