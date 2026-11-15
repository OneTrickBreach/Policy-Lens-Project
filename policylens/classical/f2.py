"""Card F2's classical row (F2/classical, Track B): a logistic regression on (premise, claim)
pair features, used as a stage-2 scorer.

**The scorer** is a plain NLI scorer (`verify.nli.NLIScorer`): `name` and `probs(pairs)`, one
row of {entailment, neutral, contradiction} per (premise, claim). The stance is applied after,
by the verdict table in `verify/support.py`, as for DeBERTa. Track C's scripts load it by
import path (`plugins.py`; docs/specs/eval.md, "Other rows' models"):

    uv run python scripts/validate_stage2.py --pool gold --unblinded ishan \
        --name gold-classical-f2 \
        --scorer policylens.classical.f2:scorer [--scorer-arg <model.json>]

**Features** (card F2, field 3), all from the pair's own text:
- TF-IDF word n-grams of the premise (the grid's n-gram range; the vocabulary from training
  premises only), and of the claim through the same vocabulary, for their cosine;
- word overlap: the share of the claim's content words in the premise, and their Jaccard;
- negation (`negex`): cue counts, the share of the premise in a scope, and the share of the
  claim's words found in the premise that sit inside a negation's scope;
- durations (`durations`): the longest stated duration against the claim's requirement, "ago",
  and vague durations;
- cue words built from the train templates only (TRAIN_CUES, each naming its template);
- which claim it is (one column per training claim), so each leaf has its own baseline.
The card's last feature, the stance, isn't in a plain NLI pair: the verdict table applies it.

**Training** (card F2, fields 4 and 5) reuses F2/deep's data and selection, so the two rows
differ in the model only: `train.verifier_data.training_pairs(..., seed=s)` on silver train
for each of the three seeds, `silver_pairs` on silver validation, `train.finetune.scores` and
`select`. The 12 grid points are C {0.1, 1, 10} × class weight {none, balanced} × n-grams
{1, 1–2}. Never dev-test (D-042) or the holdout (D-008).
"""

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from policylens.classical import durations, logreg, negex
from policylens.verify.nli import LABELS

F2_VERSION = "classical-f2-v1"
MODEL_DIR = Path(__file__).parent / "models"
MODEL_FILE = MODEL_DIR / "f2_classical.v1.json"
TRIALS_FILE = MODEL_DIR / "f2_trials.v1.json"
CS = (0.1, 1.0, 10.0)
CLASS_WEIGHTS = (None, "balanced")
NGRAMS = (1, 2)
MAX_FEATURES = 5000
MIN_DF = 2
_WORD = re.compile(r"[a-z0-9]+")
STOP = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "to",
        "and",
        "or",
        "in",
        "on",
        "at",
        "for",
        "with",
        "by",
        "from",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "has",
        "have",
        "had",
        "this",
        "that",
        "these",
        "those",
        "it",
        "its",
        "as",
        "than",
        "then",
        "there",
        "their",
        "his",
        "her",
        "patient",
        "patients",
    }
)
# Cue words, each from a train-partition template (data/notes/templates.py, partition
# "train"): near-misses that name the right care but don't establish the claim. Nothing here
# comes from validation, dev-test or holdout templates.
TRAIN_CUES = {
    "years ago": "NM-CONS-06",
    "earlier": "NM-CONS-06",
    "separate": "NM-CONS-06",
    "different": "NM-CONS-05",
    "shoulder": "NM-CONS-05",
    "knee": "NM-CONS-05",
    "hip": "NM-TX-02",
    "only when": "NM-CONS-07",
    "flares": "NM-CONS-07",
    "for a while": "VD-02",
    "at some point": "VD-11",
    "cream": "NM-CONS-14",
    "rubbed": "NM-CONS-14",
}
_CUES = {c: re.compile(rf"\b{re.escape(c)}\b", re.IGNORECASE) for c in TRAIN_CUES}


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


def _content(text: str) -> list[str]:
    return [w for w in tokens(text) if w not in STOP]


def _signed_log(v: float) -> float:
    return math.copysign(math.log1p(abs(v)), v)


DENSE = ("cosine", "overlap", "jaccard", "neg_cues", "neg_pre", "neg_post", "neg_scoped_share",
         "claim_negated_share", "dur_any", "dur_max_weeks", "dur_min_weeks", "dur_ago",
         "dur_vague", "dur_minus_required", "dur_meets_required", "dur_short_of_required",
         *(f"cue:{c}" for c in TRAIN_CUES))  # fmt: skip


def dense(premise: str, claim: str, cosine: float) -> list[float]:
    """The pair's readable features, in DENSE's order. Week counts enter as log(1 + weeks),
    so a year doesn't swamp the rest."""
    claim_words, prem_words = set(_content(claim)), set(_content(premise))
    shared = claim_words & prem_words
    negs = negex.negations(premise)
    scopes = [premise[n.scope_start : n.scope_end] for n in negs]
    negated = {w for scope in scopes for w in tokens(scope)}
    neg = negex.features(premise)
    dur = durations.features(premise, durations.required_weeks(claim))
    for k in ("dur_max_weeks", "dur_min_weeks"):
        dur[k] = math.log1p(dur[k])
    dur["dur_minus_required"] = _signed_log(dur["dur_minus_required"])
    row = {
        "cosine": cosine,
        "overlap": len(shared) / len(claim_words) if claim_words else 0.0,
        "jaccard": len(shared) / len(claim_words | prem_words) if claim_words | prem_words else 0.0,
        **neg,
        "claim_negated_share": len(shared & negated) / len(shared) if shared else 0.0,
        **dur,
        **{f"cue:{c}": float(bool(p.search(premise))) for c, p in _CUES.items()},
    }
    return [row[k] for k in DENSE]


@dataclass(frozen=True)
class Featurizer:
    tfidf: TfIdf
    claims: tuple[str, ...]  # one indicator column each, in this order

    @classmethod
    def fit(cls, premises: Sequence[str], claims: Sequence[str], n: int) -> "Featurizer":
        return cls(TfIdf.fit(premises, n), tuple(sorted(set(claims))))

    def matrix(self, pairs: Sequence[tuple[str, str]]) -> np.ndarray:
        prem = self.tfidf.transform([p for p, _ in pairs])
        clm = self.tfidf.transform([c for _, c in pairs])
        cos = (prem * clm).sum(axis=1)
        which = np.zeros((len(pairs), len(self.claims)))
        index = {c: i for i, c in enumerate(self.claims)}
        for r, (_, c) in enumerate(pairs):
            if (i := index.get(c)) is not None:
                which[r, i] = 1.0
        rows = np.array([dense(p, c, float(cos[r])) for r, (p, c) in enumerate(pairs)])
        return np.hstack([prem, rows.reshape(len(pairs), len(DENSE)), which])

    def names(self) -> list[str]:
        vocab = sorted(self.tfidf.vocab, key=self.tfidf.vocab.get)
        return [f"tfidf:{g}" for g in vocab] + list(DENSE) + [f"claim:{c}" for c in self.claims]


class Scorer:
    """The F2/classical stage-2 scorer: a plain NLI scorer over (premise, claim) pairs."""

    def __init__(self, obj: dict, sha256: str):
        if obj.get("version") != F2_VERSION:
            raise ValueError(f"a {obj.get('version')} model, not {F2_VERSION}")
        self.featurizer = Featurizer(TfIdf.from_json(obj["tfidf"]), tuple(obj["claims"]))
        self.model = logreg.Model.from_json(obj["model"])
        if set(self.model.classes) != set(LABELS):
            raise ValueError(f"the model's classes are {self.model.classes}, not {LABELS}")
        self.name = f"{F2_VERSION}/{obj['point']}-s{obj['seed']}@{sha256[:12]}"

    def probs(self, pairs: Sequence[tuple[str, str]]) -> list[dict[str, float]]:
        if not pairs:
            return []
        p = self.model.probs(self.featurizer.matrix(list(pairs)))
        return [{c: float(row[i]) for i, c in enumerate(self.model.classes)} for row in p]


def scorer(path: Path | None = None) -> Scorer:
    """The factory `--scorer policylens.classical.f2:scorer` calls, with `--scorer-arg` if given;
    the frozen model file otherwise."""
    path = Path(path) if path is not None else MODEL_FILE
    raw = path.read_bytes()
    return Scorer(json.loads(raw), hashlib.sha256(raw).hexdigest())


# --- the 12 trials (card F2, field 5) -------------------------------------------------------


def point_name(c: float, class_weight: str | None, n: int) -> str:
    return f"C{c:g}-{'bal' if class_weight else 'none'}-ng{n}"


def train_one(pairs: Sequence, c: float, class_weight: str | None,
              n: int) -> tuple[Featurizer, logreg.Model]:  # fmt: skip
    feat = Featurizer.fit([p.premise for p in pairs], [p.hypothesis for p in pairs], n)
    x = feat.matrix([(p.premise, p.hypothesis) for p in pairs])
    return feat, logreg.fit(x, [p.label for p in pairs], c=c, class_weight=class_weight,
                            classes=LABELS)  # fmt: skip


def predict(feat: Featurizer, model: logreg.Model, pairs: Sequence) -> list[str]:
    p = model.probs(feat.matrix([(q.premise, q.hypothesis) for q in pairs]))
    return [model.classes[i] for i in p.argmax(axis=1)]


def run_record(point: str, c: float, class_weight: str | None, n: int, seed: int,
               val: dict) -> dict:  # fmt: skip
    """One run in `train.finetune.select`'s shape. select breaks ties towards fewer epochs,
    no weighting and a lower learning rate; here the n-gram range, class weight and C stand in
    for them, so a tie goes to unigrams, no weighting and the stronger penalty (card F2,
    field 10 d: ties go to the simpler candidate)."""
    return {"name": f"{point}-s{seed}", "point": point, "val": val,
            "config": {"seed": seed, "lr": c, "class_weighting": class_weight is not None,
                       "epochs": n, "C": c, "class_weight": class_weight, "ngrams": n}}  # fmt: skip


def trials(train_cases, val_cases, silver, tree, seeds: Sequence[int]) -> tuple[dict, dict]:
    """All 12 points × seeds; then select's choice, refit and returned as the model file."""
    from policylens.train import finetune, verifier_data

    val_pairs, val_counts = verifier_data.silver_pairs(val_cases, silver, tree)
    gold_val = [p.label for p in val_pairs]
    runs, counts, kept = [], {}, {}
    for seed in seeds:
        pairs, cnt = verifier_data.training_pairs(train_cases, silver, tree, seed=seed)
        counts[str(seed)] = dict(sorted(cnt.items()))
        for c in CS:
            for cw in CLASS_WEIGHTS:
                for n in NGRAMS:
                    point = point_name(c, cw, n)
                    feat, model = train_one(pairs, c, cw, n)
                    val = finetune.scores(gold_val, predict(feat, model, val_pairs))
                    runs.append(run_record(point, c, cw, n, seed, val))
                    kept[(point, seed)] = (feat, model)
                    print(f"  {point} s{seed}: silver-validation macro-F1 {val['macro_f1']:.4f}")
    chosen = finetune.select(runs)
    run = next(r for r in runs if r["name"] == chosen["median_run"])
    feat, model = kept[(chosen["point"], chosen["median_seed"])]
    model_obj = {"version": F2_VERSION, "point": chosen["point"], "seed": chosen["median_seed"],
                 "settings": {k: run["config"][k] for k in ("C", "class_weight", "ngrams")},
                 "tfidf": feat.tfidf.to_json(), "claims": list(feat.claims),
                 "features": feat.names(), "model": model.to_json(),
                 "logreg": {"version": logreg.LOGREG_VERSION,
                            "iterations": logreg.ITERATIONS}}  # fmt: skip
    record = {"version": F2_VERSION, "seeds": list(seeds),
              "grid": {"C": list(CS), "class_weight": list(CLASS_WEIGHTS), "ngrams": list(NGRAMS)},
              "data": {"version": verifier_data.DATA_VERSION, "train_cases": len(train_cases),
                       "val_cases": len(val_cases), "train_counts_by_seed": counts,
                       "val_counts": dict(sorted(val_counts.items())),
                       "val_labels": dict(sorted(Counter(gold_val).items()))},
              "selection_rule": "best mean silver-validation macro-F1 over the seeds, then its "
                                "median seed (train.finetune.select)",
              "runs": runs, "selection": chosen}  # fmt: skip
    return model_obj, record


def main(argv: Sequence[str] | None = None) -> int:
    from policylens import config
    from policylens.data import cases as case_io
    from policylens.eval import runner
    from policylens.labels.agreement import read_labels
    from policylens.schemas import CriteriaTree
    from policylens.train import finetune

    ap = argparse.ArgumentParser(description="F2/classical: the 12 trials on silver train")
    ap.add_argument("--model-out", type=Path, default=MODEL_FILE)
    ap.add_argument("--trials-out", type=Path, default=TRIALS_FILE)
    a = ap.parse_args(argv)
    tree = CriteriaTree.model_validate_json(
        (config.CRITERIA_DIR / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    runner.check_frozen(tree, None, runner.FROZEN)
    train_cases = case_io.read_cases(case_io.dev_path("train"))
    val_cases = [c for c in case_io.read_cases(case_io.dev_path("validation"))
                 if c.pool == "silver"]  # fmt: skip
    silver = read_labels(config.SILVER_DEV)
    model_obj, record = trials(train_cases, val_cases, silver, tree, finetune.SEEDS)
    for path, obj in ((a.model_out, model_obj), (a.trials_out, record)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    best = record["selection"]["table"][0]
    print(
        f"chosen {record['selection']['median_run']}: mean silver-validation macro-F1 "
        f"{best['mean_macro_f1']} over {best['seeds']} seeds; wrote {a.model_out.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
