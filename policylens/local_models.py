"""Pinned local models (PLAN.md §10.1): exact revisions, and only the files each one needs.

Downloading is explicit: `uv run python scripts/fetch_models.py` on the Track C machine.
Everything else loads with `path(role)`, which never touches the network and says what to
run when a model is missing. Weights land in the in-project cache (HF_HOME=.cache/hf).
"""

from dataclasses import dataclass
from pathlib import Path

from policylens.config import HF_HOME

HUB_CACHE = HF_HOME / "hub"
_TOKENIZER = ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json")


@dataclass(frozen=True)
class LocalModel:
    repo: str
    revision: str  # full commit SHA, checked on 2026-10-28
    files: tuple[str, ...]  # allow_patterns: one weight format, no ONNX, no images
    license: str


MODELS = {
    "embedder": LocalModel(
        "BAAI/bge-m3",
        "5617a9f61b028005a4858fdac845db406aefb181",
        (
            "config.json",
            "config_sentence_transformers.json",
            "modules.json",
            "sentence_bert_config.json",
            "1_Pooling/config.json",
            "pytorch_model.bin",  # the repo has no safetensors for the PyTorch weights
            "sentencepiece.bpe.model",
            *_TOKENIZER,
        ),
        "MIT",
    ),
    "reranker": LocalModel(
        "BAAI/bge-reranker-v2-m3",
        "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
        ("config.json", "model.safetensors", "sentencepiece.bpe.model", *_TOKENIZER),
        "Apache-2.0",
    ),
    "nli_large": LocalModel(
        "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli",
        "b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7",
        ("config.json", "added_tokens.json", "model.safetensors", "spm.model", *_TOKENIZER),
        "MIT",
    ),
    "nli_base": LocalModel(
        "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli",
        "6f5cf0a2b59cabb106aca4c287eed12e357e90eb",
        ("config.json", "added_tokens.json", "model.safetensors", "spm.model", *_TOKENIZER),
        "MIT",
    ),
}


class ModelMissing(RuntimeError):
    pass


def _snapshot(role: str, *, local_files_only: bool) -> Path:
    from huggingface_hub import snapshot_download

    m = MODELS[role]
    return Path(
        snapshot_download(
            m.repo,
            revision=m.revision,
            allow_patterns=list(m.files),
            # Explicit, so HF_HUB_CACHE or an early import of huggingface_hub (which reads
            # HF_HOME once) can never move the weights out of the project.
            cache_dir=HUB_CACHE,
            local_files_only=local_files_only,
        )
    )


def path(role: str) -> Path:
    """The local snapshot of a pinned model. Never downloads."""
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        return _snapshot(role, local_files_only=True)
    except LocalEntryNotFoundError:
        m = MODELS[role]
        raise ModelMissing(
            f"{m.repo}@{m.revision[:8]} isn't downloaded. On the Track C machine, run "
            f"`uv run python scripts/fetch_models.py {role}`."
        ) from None


def fetch(role: str) -> Path:
    """Download a pinned model's files (only those), or confirm they're already here."""
    return _snapshot(role, local_files_only=False)
