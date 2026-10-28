"""Disk cache for LLM responses (PLAN.md §10.2).

Free models get retired and can't reproduce text bit for bit, so every response is kept.
The key covers the §10.2 fields (model ID, prompt version, criterion set, document hashes,
sample index) plus a hash of the exact messages and request parameters, so editing a
prompt without bumping its version can never return a stale answer.
"""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from policylens.config import LLM_CACHE_DIR


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def cache_key(
    *,
    model: str,
    prompt_version: str,
    messages: list[dict],
    params: dict,
    sample_index: int = 0,
    criteria_hash: str | None = None,
    document_hashes: tuple[str, ...] | list[str] = (),
) -> str:
    material = {
        "model": model,
        "prompt_version": prompt_version,
        "criteria_hash": criteria_hash,
        "document_hashes": sorted(document_hashes),
        "sample_index": sample_index,
        "messages_sha256": hashlib.sha256(_canonical(messages).encode()).hexdigest(),
        "params": params,
    }
    return hashlib.sha256(_canonical(material).encode()).hexdigest()


class DiskCache:
    """One JSON file per key under `root/<key[:2]>/<key>.json`, written atomically."""

    def __init__(self, root: Path = LLM_CACHE_DIR):
        self.root = Path(root)

    def path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict | None:
        try:
            return json.loads(self.path(key).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None  # a torn or corrupt entry is a miss; the next put replaces it

    def put(self, key: str, record: dict) -> None:
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(record, f, ensure_ascii=False, indent=1, sort_keys=True)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
