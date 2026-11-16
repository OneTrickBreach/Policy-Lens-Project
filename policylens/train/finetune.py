"""C10.3: fine-tune DeBERTa-v3-base NLI as the stage-2 verifier (card F2's deep candidate).

- **Start point:** the pinned `nli_base` role, `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`
  (PLAN.md §10.1), not raw `deberta-v3-base`. Its three-way head is kept, so the verdict
  mapping in `verify/support.py` applies unchanged, and the result loads as any NLI scorer.
- **Grid** (card F2, field 5): learning rate {1, 2, 3}e-5, class weighting {on, off}, {3, 5}
  epochs, each with three training seeds: 36 runs. Early stopping keeps the epoch with the
  best validation macro-F1 over the three NLI labels.
- **Training:** fp32 weights under bf16 autocast on the GPU (PLAN.md §10.1), AdamW with weight
  decay 0.01, linear warmup over the first 10% of steps then linear decay, batch 16,
  gradient norm clipped at 1. Class weighting is inverse frequency, n / (3 · count).
- **Selection** (`select`, fixed before any gold number is read): the grid point with the
  best mean validation macro-F1 over its three seeds; the deployed checkpoint is that point's
  median seed. Validation here is silver validation, so gold validation stays out of every
  choice and the C9.3 measurement on it is not in-sample.

torch and transformers are imported inside `train` only: the selection, metrics and weights
below run anywhere (CI has no torch).
"""

import json
import math
import statistics
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from policylens import local_models
from policylens.repro import seed_everything
from policylens.verify.nli import LABELS

BASE_ROLE = "nli_base"
SEEDS = (20261030, 20261031, 20261032)
LEARNING_RATES = (1e-5, 2e-5, 3e-5)
WEIGHTING = (True, False)
EPOCHS = (3, 5)
VERIFIER_VERSION = "policylens-verifier-v1"
META_FILE = "verifier.json"


@dataclass(frozen=True)
class TrainConfig:
    lr: float
    class_weighting: bool
    epochs: int
    seed: int
    batch_size: int = 16
    max_length: int = 512
    warmup_ratio: float = 0.1
    weight_decay: float = 0.01
    clip_norm: float = 1.0

    @property
    def point(self) -> str:
        """The grid point, without the seed."""
        return f"lr{self.lr:.0e}-w{'on' if self.class_weighting else 'off'}-e{self.epochs}"

    @property
    def name(self) -> str:
        return f"{self.point}-s{self.seed}"


def grid(seeds: Sequence[int] = SEEDS) -> list[TrainConfig]:
    return [TrainConfig(lr, w, e, s) for lr in LEARNING_RATES for w in WEIGHTING
            for e in EPOCHS for s in seeds]  # fmt: skip


def class_weights(labels: Sequence[str]) -> list[float]:
    """Inverse-frequency weights in LABELS order, n / (k · count); 1.0 for an absent class."""
    counts, n = Counter(labels), len(labels)
    return [n / (len(LABELS) * counts[c]) if counts[c] else 1.0 for c in LABELS]


def scores(gold: Sequence[str], pred: Sequence[str]) -> dict:
    """Per-label precision, recall and F1, macro-F1 over the three labels, and accuracy."""
    if len(gold) != len(pred):
        raise ValueError("gold and predictions differ in length")
    per = {}
    for c in LABELS:
        tp = sum(g == c and p == c for g, p in zip(gold, pred, strict=True))
        fp = sum(g != c and p == c for g, p in zip(gold, pred, strict=True))
        fn = sum(g == c and p != c for g, p in zip(gold, pred, strict=True))
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        per[c] = {"precision": prec, "recall": rec, "f1": 2 * prec * rec / (prec + rec)
                  if prec + rec else 0.0, "support": tp + fn}  # fmt: skip
    return {
        "macro_f1": sum(per[c]["f1"] for c in LABELS) / len(LABELS),
        "accuracy": sum(g == p for g, p in zip(gold, pred, strict=True)) / len(gold)
        if gold
        else 0.0,
        "per_label": per,
        "n": len(gold),
    }


def _simplicity(point: dict) -> tuple:
    # Ties go to the simpler candidate (card F2, field 10 d): fewer epochs, no weighting, a
    # lower learning rate.
    return (point["epochs"], point["class_weighting"], point["lr"])


def select(runs: Sequence[dict], *, simpler: Callable[[dict], tuple] | None = None) -> dict:
    """The grid point with the best mean validation macro-F1 over its seeds (rounded to 4
    places, so float noise can't break a tie), then its median seed by the same measure.
    Every point must have the same seeds.

    Ties go to the simpler point (card F2, field 10 d). By default that is this model's grid:
    fewer epochs, no weighting, a lower learning rate. Another row passes `simpler`, a key on
    a run's config that sorts the simplest first (the classical model: a smaller C, say). Its
    table then lists each point's settings, whatever they are, instead of the three above."""
    points: dict[str, list[dict]] = {}
    for r in runs:
        points.setdefault(r["point"], []).append(r)
    seeds = {p: sorted(r["config"]["seed"] for r in rs) for p, rs in points.items()}
    if len({tuple(s) for s in seeds.values()}) != 1:
        raise ValueError(f"grid points have different seeds: {seeds}")
    table = []
    for p, rs in points.items():
        f1s = [r["val"]["macro_f1"] for r in rs]
        c = rs[0]["config"]
        if simpler is None:
            row = {"point": p, "lr": c["lr"], "class_weighting": c["class_weighting"],
                   "epochs": c["epochs"]}  # fmt: skip
        else:
            row = {"point": p, "settings": {k: v for k, v in c.items() if k != "seed"}}
        table.append({**row, "mean_macro_f1": round(statistics.fmean(f1s), 4),
                      "sd_macro_f1": statistics.stdev(f1s) if len(f1s) > 1 else 0.0,
                      "seeds": len(rs)})  # fmt: skip
    if simpler is None:
        table.sort(key=lambda t: (-t["mean_macro_f1"], _simplicity(t)))
    else:
        first = {p: rs[0]["config"] for p, rs in points.items()}
        table.sort(key=lambda t: (-t["mean_macro_f1"], simpler(first[t["point"]])))
    best = table[0]
    ranked = sorted(points[best["point"]], key=lambda r: (r["val"]["macro_f1"],
                                                          r["config"]["seed"]))  # fmt: skip
    median = ranked[(len(ranked) - 1) // 2]
    return {"point": best["point"], "median_seed": median["config"]["seed"],
            "median_run": median["name"], "table": table}  # fmt: skip


def _encode(tok, pairs, max_length: int, device):
    return tok([p.premise for p in pairs], [p.hypothesis for p in pairs], return_tensors="pt",
               padding=True, truncation="only_first", max_length=max_length).to(device)  # fmt: skip


def predict(model, tok, pairs, *, labels: Sequence[str], batch_size: int = 64,
            max_length: int = 512) -> list[dict[str, float]]:  # fmt: skip
    """Probabilities per pair, in model label order mapped to names, under bf16 autocast."""
    import torch

    device = next(model.parameters()).device
    out = []
    model.eval()
    with torch.inference_mode():
        for i in range(0, len(pairs), batch_size):
            enc = _encode(tok, pairs[i : i + batch_size], max_length, device)
            with torch.autocast(device.type, dtype=torch.bfloat16, enabled=device.type == "cuda"):
                logits = model(**enc).logits
            for row in logits.float().softmax(dim=-1).tolist():
                out.append(dict(zip(labels, row, strict=True)))
    return out


def train(config: TrainConfig, train_pairs: Sequence, val_pairs: Sequence, *,
          save_to: Path | None = None, device: str | None = None, log=print) -> dict:  # fmt: skip
    """One grid run. Returns its history and best-epoch validation scores; with `save_to`,
    writes the best epoch's weights (bf16, the dtype stage 2 runs in), tokenizer and a
    `verifier.json` naming the run."""
    import torch
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        get_linear_schedule_with_warmup,
    )

    seed_everything(config.seed)
    torch.cuda.manual_seed_all(config.seed)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    where = local_models.path(BASE_ROLE)
    tok = AutoTokenizer.from_pretrained(where)
    model = AutoModelForSequenceClassification.from_pretrained(where, dtype=torch.float32)
    model = model.to(device)
    names = [model.config.id2label[i].lower() for i in range(len(LABELS))]
    if sorted(names) != sorted(LABELS):
        raise ValueError(f"{where} has labels {names}, not {LABELS}")
    index = {n: i for i, n in enumerate(names)}

    decay = [
        p for n, p in model.named_parameters() if not any(k in n for k in ("bias", "LayerNorm"))
    ]
    no_decay = [
        p for n, p in model.named_parameters() if any(k in n for k in ("bias", "LayerNorm"))
    ]
    opt = torch.optim.AdamW([{"params": decay, "weight_decay": config.weight_decay},
                             {"params": no_decay, "weight_decay": 0.0}], lr=config.lr)  # fmt: skip
    per_epoch = math.ceil(len(train_pairs) / config.batch_size)
    total = per_epoch * config.epochs
    sched = get_linear_schedule_with_warmup(opt, int(config.warmup_ratio * total), total)
    weights = class_weights([p.label for p in train_pairs]) if config.class_weighting else None
    loss_fn = torch.nn.CrossEntropyLoss(
        weight=torch.tensor([weights[LABELS.index(n)] for n in names], device=device)
        if weights
        else None
    )
    gen = torch.Generator().manual_seed(config.seed)
    history, best, best_state = [], None, None
    start = time.perf_counter()
    for epoch in range(1, config.epochs + 1):
        model.train()
        order = torch.randperm(len(train_pairs), generator=gen).tolist()
        total_loss = 0.0
        for b in range(per_epoch):
            batch = [
                train_pairs[i] for i in order[b * config.batch_size : (b + 1) * config.batch_size]
            ]
            enc = _encode(tok, batch, config.max_length, device)
            y = torch.tensor([index[p.label] for p in batch], device=device)
            with torch.autocast(device.split(":")[0], dtype=torch.bfloat16,
                                enabled=device.startswith("cuda")):  # fmt: skip
                logits = model(**enc).logits
            loss = loss_fn(logits.float(), y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), config.clip_norm)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            total_loss += loss.item()
        probs = predict(model, tok, val_pairs, labels=names, max_length=config.max_length)
        val = scores([p.label for p in val_pairs], [max(r, key=r.get) for r in probs])
        history.append({"epoch": epoch, "train_loss": total_loss / per_epoch,
                        "val_macro_f1": val["macro_f1"],
                        "val_accuracy": val["accuracy"]})  # fmt: skip
        log(f"  {config.name} epoch {epoch}: loss {total_loss / per_epoch:.4f}, "
            f"val macro-F1 {val['macro_f1']:.4f}")  # fmt: skip
        if best is None or val["macro_f1"] > best[1]["macro_f1"]:
            best = (epoch, val)
            best_state = {k: v.detach().to("cpu", copy=True) for k, v in model.state_dict().items()}
    seconds = time.perf_counter() - start
    model.load_state_dict(best_state)
    result = {"name": config.name, "point": config.point, "config": asdict(config),
              "history": history, "best_epoch": best[0], "val": best[1],
              "train_pairs": len(train_pairs), "val_pairs": len(val_pairs),
              "train_seconds": round(seconds, 1), "device": device}  # fmt: skip
    if save_to is not None:
        save_to.mkdir(parents=True, exist_ok=True)
        model.to(torch.bfloat16).save_pretrained(save_to, safe_serialization=True)
        tok.save_pretrained(save_to)
        meta = {"name": f"{VERIFIER_VERSION}/{config.name}", "base": BASE_ROLE,
                "base_model": f"{local_models.MODELS[BASE_ROLE].repo}@"
                              f"{local_models.MODELS[BASE_ROLE].revision}",
                "config": asdict(config), "best_epoch": best[0]}  # fmt: skip
        (save_to / META_FILE).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8",
                                         newline="\n")  # fmt: skip
    del model, opt, best_state
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
    return result
