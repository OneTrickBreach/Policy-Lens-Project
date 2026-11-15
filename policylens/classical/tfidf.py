"""TF-IDF over word n-grams, in numpy only (cards F2 and F3's classical rows).

Smoothed IDF, ln((1 + n) / (1 + df)) + 1, and rows scaled to unit length: scikit-learn's
defaults. The vocabulary is the n-grams in at least `min_df` documents, the `max_features`
most frequent kept (ties by the n-gram itself), so the same documents give the same
vocabulary. A row fits it on its own training text only.
"""

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

MAX_FEATURES = 5000
MIN_DF = 2
_WORD = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def ngrams(text: str, n: int) -> list[str]:
    words = tokens(text)
    return [" ".join(words[i : i + k]) for k in range(1, n + 1) for i in range(len(words) - k + 1)]


@dataclass(frozen=True)
class TfIdf:
    """Smoothed TF-IDF over word n-grams, rows scaled to unit length (scikit-learn's default)."""

    n: int
    vocab: dict[str, int]
    idf: np.ndarray

    @classmethod
    def fit(cls, docs: Sequence[str], n: int, max_features: int = MAX_FEATURES,
            min_df: int = MIN_DF) -> "TfIdf":  # fmt: skip
        df = Counter(g for d in docs for g in set(ngrams(d, n)))
        kept = sorted((g for g, k in df.items() if k >= min_df), key=lambda g: (-df[g], g))
        kept = sorted(kept[:max_features])
        idf = np.array([math.log((1 + len(docs)) / (1 + df[g])) + 1 for g in kept])
        return cls(n, {g: i for i, g in enumerate(kept)}, idf)

    def transform(self, docs: Sequence[str]) -> np.ndarray:
        out = np.zeros((len(docs), len(self.vocab)))
        for r, d in enumerate(docs):
            for g, k in Counter(ngrams(d, self.n)).items():
                if (i := self.vocab.get(g)) is not None:
                    out[r, i] = k
        out *= self.idf
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return np.divide(out, norms, out=np.zeros_like(out), where=norms > 0)

    def to_json(self) -> dict:
        return {"n": self.n, "vocab": sorted(self.vocab, key=self.vocab.get),
                "idf": self.idf.tolist()}  # fmt: skip

    @classmethod
    def from_json(cls, obj: dict) -> "TfIdf":
        return cls(obj["n"], {g: i for i, g in enumerate(obj["vocab"])}, np.array(obj["idf"]))
