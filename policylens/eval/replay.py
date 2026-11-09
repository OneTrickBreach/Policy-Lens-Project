"""Recorded model outputs, so CI can run the real pipeline code with no GPU and no key (C9.2,
D-046).

A recording run on the Track C machine wraps each model the pipeline calls and keeps what it
returned, keyed by exactly what it was given:
- the embedder: each text's vector (the retrieval queries; chunk vectors come through the
  embedding cache, so the recording keeps those cache entries);
- the reranker: each (query, passage) pair's score;
- the NLI model: each (premise, hypothesis) pair's probabilities;
- the LLM: each request's cache entry, truncated answers included.

A replay serves those back, and refuses anything it wasn't given. So if a change alters a
chunk, a query, a prompt or a premise, the replay can't answer it, and CI fails with a
message to record again on the Track C machine (PLAN.md §11.2), rather than scoring the old
outputs as if they were the new code's.

Floats round-trip exactly: a float32 vector or score, as a Python float, is written to JSON
and read back bit for bit.

One answer per question. On the GPU, the same input can score a little differently in a
different batch (the padding changes), and a replay can hold only one answer per input. So
while recording, an input asked a second time gets the answer it got the first time, and the
live run uses exactly what its replay will serve (WC12: the gold suite's stage-2 scores).
"""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from policylens.llm.cache import DiskCache
from policylens.retrieval.dense import EmbeddingCache

REFRESH = "record it again on the Track C machine: uv run python scripts/fast_gate.py record"


class ReplayMiss(RuntimeError):
    """The replay was asked for something no recording run saw."""

    def __init__(self, what: str):
        # Each script that replays says which recording to refresh (fast_gate.py, reproduce.py).
        super().__init__(f"no recorded output for {what}; the code changed what it asks")


def key(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


class Store:
    """Every recorded output of the three local models, in one JSON file."""

    KINDS = ("embedder", "reranker", "nli")

    def __init__(self, path: Path):
        self.path = Path(path)
        data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.names = {k: data.get(k, {}).get("name") for k in self.KINDS}
        self.entries = {k: dict(data.get(k, {}).get("entries", {})) for k in self.KINDS}

    def save(self) -> None:
        data = {k: {"name": self.names[k], "entries": dict(sorted(self.entries[k].items()))}
                for k in self.KINDS}  # fmt: skip
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=0, sort_keys=True) + "\n",
                             encoding="utf-8", newline="\n")  # fmt: skip

    def name(self, kind: str) -> str:
        if not self.names[kind]:
            raise ReplayMiss(f"the {kind}'s name (nothing was recorded)")
        return self.names[kind]

    def get(self, kind: str, k: str, what: str):
        try:
            return self.entries[kind][k]
        except KeyError:
            raise ReplayMiss(what) from None


# ---- Recording (Track C machine) ------------------------------------------------------------


class RecordingEmbedder:
    def __init__(self, inner, store: Store):
        self.inner, self.store, self.name = inner, store, inner.name
        store.names["embedder"] = inner.name

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        vectors = np.asarray(self.inner.embed(texts), dtype=np.float32)
        seen = self.store.entries["embedder"]
        for i, (text, v) in enumerate(zip(texts, vectors, strict=True)):
            k = key(text)
            if k in seen:  # one answer per question (module docstring)
                vectors[i] = np.asarray(seen[k], dtype=np.float32)
            else:
                seen[k] = [float(x) for x in v]
        return vectors


class RecordingReranker:
    def __init__(self, inner, store: Store):
        self.inner, self.store, self.name = inner, store, inner.name
        store.names["reranker"] = inner.name

    def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        out = list(self.inner.scores(query, texts))
        seen = self.store.entries["reranker"]
        for i, (text, s) in enumerate(zip(texts, out, strict=True)):
            out[i] = seen.setdefault(key(query, text), float(s))  # one answer per question
        return out


class RecordingNLI:
    def __init__(self, inner, store: Store):
        self.inner, self.store, self.name = inner, store, inner.name
        store.names["nli"] = inner.name

    def probs(self, pairs: Sequence[tuple[str, str]]) -> list[dict[str, float]]:
        out = list(self.inner.probs(pairs))
        seen = self.store.entries["nli"]
        for i, ((premise, hypothesis), p) in enumerate(zip(pairs, out, strict=True)):
            k = key(premise, hypothesis)
            if k not in seen:
                seen[k] = {label: float(v) for label, v in p.items()}
            out[i] = dict(seen[k])  # one answer per question (module docstring)
        return out


# ---- The recording's own layout -------------------------------------------------------------
# A recording is committed, so it is cloned onto other machines. Windows refuses paths over 260
# characters, and the live caches' layout (<embedder slug>/<2 hex>/<64 hex>.npy) made the
# recording's paths 139 characters long, so a clone into a deep folder failed. The recording
# keeps its entries at short paths: at most 75 characters. With the repository's other paths
# (94 at most) and the virtual environment's (about 105), clone folders up to about 150
# characters work. The live caches under .cache/ keep their layout. The first 32 hex digits
# of a SHA-256 key (128 bits) are as good as the whole one for a few thousand entries.

KEY_CHARS = 32


class RecordedEmbeddingCache(EmbeddingCache):
    """Recorded chunk vectors: `<root>/<8 hex of the embedder's name>/<32 hex of the key>.npy`.
    The embedder's full name is in the recording's models.json."""

    def path(self, embedder_name: str, key: str) -> Path:
        tag = hashlib.sha256(embedder_name.encode("utf-8")).hexdigest()[:8]
        return self.root / tag / f"{key[:KEY_CHARS]}.npy"


class RecordedDiskCache(DiskCache):
    """Recorded LLM cache entries: `<root>/<32 hex of the key>.json`."""

    def path(self, key: str) -> Path:
        return self.root / f"{key[:KEY_CHARS]}.json"


class TeeDiskCache(DiskCache):
    """The LLM cache, copying every entry the run reads or writes into `copy`."""

    def __init__(self, primary: DiskCache, copy: DiskCache):
        super().__init__(primary.root)
        self.copy = copy

    def get(self, k: str) -> dict | None:
        hit = super().get(k)
        if hit is not None:
            self.copy.put(k, hit)
        return hit

    def put(self, k: str, record: dict) -> None:
        super().put(k, record)
        self.copy.put(k, record)


class TeeEmbeddingCache(EmbeddingCache):
    """The embedding cache, copying every entry the run reads or writes into `copy`."""

    def __init__(self, primary: EmbeddingCache, copy: EmbeddingCache):
        super().__init__(primary.root)
        self.copy = copy

    def get(self, embedder_name: str, k: str, rows: int) -> np.ndarray | None:
        hit = super().get(embedder_name, k, rows)
        if hit is not None:
            self.copy.put(embedder_name, k, hit)
        return hit

    def put(self, embedder_name: str, k: str, array: np.ndarray) -> None:
        super().put(embedder_name, k, array)
        self.copy.put(embedder_name, k, array)


# ---- Replay (CI) ----------------------------------------------------------------------------


class ReplayEmbedder:
    def __init__(self, store: Store):
        self.store, self.name = store, store.name("embedder")

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        rows = [self.store.get("embedder", key(t), f"an embedding of {t[:60]!r}") for t in texts]
        return np.asarray(rows, dtype=np.float32)


class ReplayReranker:
    def __init__(self, store: Store):
        self.store, self.name = store, store.name("reranker")

    def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        return [self.store.get("reranker", key(query, t), f"a rerank score of {t[:60]!r}")
                for t in texts]  # fmt: skip


class ReplayNLI:
    def __init__(self, store: Store):
        self.store, self.name = store, store.name("nli")

    def probs(self, pairs: Sequence[tuple[str, str]]) -> list[dict[str, float]]:
        return [self.store.get("nli", key(p, h), f"an NLI verdict on {p[:60]!r}")
                for p, h in pairs]  # fmt: skip
