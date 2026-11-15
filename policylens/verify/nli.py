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


class CheckedScorer:
    """Another row's stage-2 scorer (card F2's classical row), held to the NLIScorer contract
    on every call: one row of the three labels per pair, each in [0, 1], summing to 1.

    Its name must not be one with a recorded operating point (`decide.thresholds`), so it
    can't borrow another verifier's threshold: a scorer without its own approves nothing in
    gate mode (rule 5, D-055)."""

    def __init__(self, inner):
        from policylens.decide.thresholds import OPERATING_POINTS

        name = getattr(inner, "name", None)
        if not isinstance(name, str) or not name or any(c.isspace() for c in name):
            raise ValueError(f"a scorer needs a name with no spaces, not {name!r}")
        if name in OPERATING_POINTS:
            raise ValueError(f"{name} is a C10.3 verifier's name; give the scorer its own")
        if not callable(getattr(inner, "probs", None)):
            raise ValueError(f"{name} has no probs(pairs) method")
        self.inner, self.name = inner, name

    def probs(self, pairs: Sequence[tuple[str, str]]) -> list[dict[str, float]]:
        out = list(self.inner.probs(pairs))
        if len(out) != len(pairs):
            raise ValueError(f"{self.name} returned {len(out)} rows for {len(pairs)} pairs")
        rows = []
        for row in out:
            if set(row) != set(LABELS):
                raise ValueError(f"{self.name} returned labels {sorted(row)}, not {LABELS}")
            p = {k: float(row[k]) for k in LABELS}
            if any(not 0.0 <= v <= 1.0 for v in p.values()) or abs(sum(p.values()) - 1) > 1e-4:
                raise ValueError(f"{self.name} returned {p}: not probabilities summing to 1")
            rows.append(p)
        return rows


def load_scorer(spec: str, arg: Path | None = None) -> CheckedScorer:
    """A stage-2 scorer from `package.module:factory` inside policylens (`plugins.load`)."""
    from policylens import plugins

    return CheckedScorer(plugins.load(spec, arg))
