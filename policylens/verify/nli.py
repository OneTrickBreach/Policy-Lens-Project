"""A three-way NLI model as a stage-2 scorer (C8.3): premise, hypothesis → probabilities.

DeBERTa-v3-large (MNLI, FEVER, ANLI, LingNLI, WANLI) off the shelf, the pinned `nli_large`
role, in bf16 on the GPU: the C5.5 smoke test found it within 0.008 of fp32. The base model
(`nli_base`) is the fine-tuning start point for C10.3 and loads the same way.

C10.3's fine-tuned verifier loads from its checkpoint directory (`checkpoint=`), named by
the run in its `verifier.json` and the first 12 hex digits of its weights' SHA-256, so two
checkpoints with the same run name never share a name in provenance.
"""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from policylens import local_models

LABELS = ("entailment", "neutral", "contradiction")


class NLIScorer(Protocol):
    name: str

    def probs(self, pairs: Sequence[tuple[str, str]]) -> list[dict[str, float]]:
        """For each (premise, hypothesis): {"entailment", "neutral", "contradiction"} → p."""
        ...


class DebertaNLI:
    """The pinned NLI checkpoint. Loads the local snapshot only; never downloads."""

    def __init__(
        self,
        role: str = "nli_large",
        *,
        checkpoint: Path | None = None,
        device: str | None = None,
        batch_size: int = 16,
        max_length: int = 512,
    ):
        import torch

        self.role, self.batch_size, self.max_length = role, batch_size, max_length
        self.checkpoint = Path(checkpoint) if checkpoint is not None else None
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.dtype = torch.bfloat16 if self.device.startswith("cuda") else torch.float32
        if self.checkpoint is None:
            m = local_models.MODELS[role]
            self.name = f"{m.repo}@{m.revision[:12]}"
        else:
            self.name = checkpoint_name(self.checkpoint)
        self._model = self._tok = self._labels = None

    def _load(self):
        if self._model is None:
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            where = self.checkpoint or local_models.path(self.role)
            self._tok = AutoTokenizer.from_pretrained(where)
            model = AutoModelForSequenceClassification.from_pretrained(where, dtype=self.dtype)
            self._model = model.to(self.device).eval()
            self._labels = [model.config.id2label[i].lower() for i in range(len(LABELS))]
            if sorted(self._labels) != sorted(LABELS):
                raise ValueError(f"{self.name} has labels {self._labels}, not {LABELS}")
        return self._model

    def probs(self, pairs: Sequence[tuple[str, str]]) -> list[dict[str, float]]:
        import torch

        model, out = self._load(), []
        for i in range(0, len(pairs), self.batch_size):
            batch = pairs[i : i + self.batch_size]
            enc = self._tok([p for p, _ in batch], [h for _, h in batch], return_tensors="pt",
                            padding=True, truncation="only_first",
                            max_length=self.max_length).to(self.device)  # fmt: skip
            with torch.inference_mode():
                p = model(**enc).logits.float().softmax(dim=-1).tolist()
            out += [dict(zip(self._labels, row, strict=True)) for row in p]
        return out


def weights_sha256(checkpoint: Path) -> str:
    return hashlib.sha256((Path(checkpoint) / "model.safetensors").read_bytes()).hexdigest()


def checkpoint_name(checkpoint: Path) -> str:
    """`<run name from verifier.json>@<12 hex of the weights' SHA-256>`."""
    checkpoint = Path(checkpoint)
    meta = checkpoint / "verifier.json"
    if not meta.exists():
        raise FileNotFoundError(f"{checkpoint} has no verifier.json: not a C10.3 checkpoint")
    run = json.loads(meta.read_text(encoding="utf-8"))["name"]
    return f"{run}@{weights_sha256(checkpoint)[:12]}"
