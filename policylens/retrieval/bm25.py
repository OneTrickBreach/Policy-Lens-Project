"""Okapi BM25 over one case's chunks (C6.1). Pure Python: a case has a few dozen chunks.

IDF is Lucene's, log(1 + (N - df + 0.5) / (df + 0.5)), which stays positive. The classic
Robertson IDF goes negative for a term in more than half the chunks, which in a corpus this
small would punish the words a criterion is about.
"""

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from policylens.retrieval.chunk import Chunk

_TOKEN = re.compile(r"[^\W_]+")  # runs of letters and digits, any script


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.casefold())


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class BM25Index:
    def __init__(self, chunks: Sequence[Chunk], *, k1: float = 1.2, b: float = 0.75):
        self.chunks = list(chunks)
        self.k1, self.b = k1, b
        self._tf = [Counter(tokenize(c.text)) for c in self.chunks]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = sum(self._len) / len(self._len) if self._len else 0.0
        n = len(self.chunks)
        df = Counter(term for tf in self._tf for term in tf)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def scores(self, query: str) -> list[float]:
        """One score per chunk, in chunk order. Each query term counts once."""
        terms = [t for t in dict.fromkeys(tokenize(query)) if t in self.idf]
        out = []
        for tf, length in zip(self._tf, self._len, strict=True):
            norm = self.k1 * (1 - self.b + self.b * length / self._avg) if self._avg else self.k1
            out.append(
                sum(self.idf[t] * tf[t] * (self.k1 + 1) / (tf[t] + norm) for t in terms if tf[t])
            )
        return out

    def search(self, query: str, k: int = 10) -> list[Hit]:
        """The top k chunks with a positive score, best first; ties keep chunk order."""
        scored = [(s, i) for i, s in enumerate(self.scores(query)) if s > 0]
        scored.sort(key=lambda si: (-si[0], si[1]))
        return [Hit(self.chunks[i], s) for s, i in scored[:k]]
