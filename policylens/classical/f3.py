"""Card F3's classical row (F3/classical, Track B): a logistic regression per criterion, read
through Track C's hook (`baselines/classical.py`; docs/specs/eval.md, "Other rows' models"):

    uv run python scripts/run_eval.py classical --classical policylens.classical.f3:model \
        [--classical-arg <model.json>] --name classical-f3-validation-silver ...

**What it reads** (card F3, field 3): for each automatable leaf, the top-k passages BM25 finds
in the chart with the leaf's retrieval query. That is the configuration B1 and PolicyLens share:
`retrieval.chunk_document`, `BM25Index`, `retrieval.hybrid.query_for`. The features are:
- TF-IDF word n-grams (1–2) of the k passages together, with the vocabulary from that leaf's
  training passages only (`classical/tfidf.py`);
- negation cue counts over the passages (`classical/negex.py`);
- stated durations against the leaf's requirement (`classical/durations.py`);
- flags from the structured record: how many rendered resources of each kind the chart holds,
  and how many procedures name therapy.

**What it says.** Each leaf's model gives MET, NOT_MET or NOT_DOCUMENTED. Its evidence is the
passage that pushes hardest towards that status. Its margin is the gap between the two most
likely statuses:
- MET or NOT_MET with a margin at least the model's `margin`: an accepted reading, SUPPORTS or
  REFUTES. Its score is that status's probability;
- NOT_DOCUMENTED with a margin at least `margin`: no reading, so the leaf is NOT_DOCUMENTED;
- anything below `margin`: one reading the model doesn't accept, with the stance of its most
  likely documented status. The hook makes that leaf NEEDS_JUDGMENT (D-054), so an uncertain
  red flag goes to a nurse, never to a records request (D-021).
JUDGMENT and UNRESOLVABLE leaves get no reading: the hook sends them to judgment whatever.

**Training** (card F3, fields 4 and 5): silver-train criterion labels, NEEDS_JUDGMENT units left
out, since the model predicts the three statuses only. The 12 points are C {0.1, 1, 10} × class
weight {none, balanced} × k {3, 5}, each on three bootstrap resamples of the 120 training cases
(seeds `train.finetune.SEEDS`).

**Selection, fixed before any run:** the best mean silver-validation score over the three seeds,
then that point's median seed (`train.finetune.select`, with k, class weight and C in the places
of its tie-breaking keys, so a tie goes to the smaller k, no weighting and the stronger penalty).
The score is the mean over automatable leaves of the macro-F1 over the three statuses, on
validation's silver cases, NEEDS_JUDGMENT units left out.

**The margin, fixed before any curve is drawn** (Track C, Nov 15, like D-055's operating point):
the smallest margin at which neither silver nor gold validation has a false approval, a case
the system auto-approves whose label-derived outcome isn't AUTO_APPROVE. Raising the margin
only turns accepted readings into unaccepted ones, so it only removes approvals.

Never dev-test (D-042) or the holdout (D-008).
"""

import argparse
import hashlib
import json
import math
import random
import re
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from policylens.classical import durations, logreg, negex
from policylens.classical.tfidf import TfIdf

F3_VERSION = "classical-f3-v1"
MODEL_DIR = Path(__file__).parent / "models"
MODEL_FILE = MODEL_DIR / "f3_classical.v1.json"
TRIALS_FILE = MODEL_DIR / "f3_trials.v1.json"
CS = (0.1, 1.0, 10.0)
CLASS_WEIGHTS = (None, "balanced")
KS = (3, 5)
NGRAMS = 2
MAX_FEATURES = 2000
STATUSES = ("MET", "NOT_MET", "NOT_DOCUMENTED")
CURVE_COMMIT = "0000000"  # the margin curve keeps no Decision; provenance needs a hex SHA
STANCE = {"MET": "SUPPORTS", "NOT_MET": "REFUTES"}
RECORD_TYPES = ("Procedure", "MedicationRequest", "CarePlan", "Condition", "Observation")
THERAPY = re.compile(r"therap|rehab|physio", re.IGNORECASE)
DENSE = ("neg_cues", "neg_pre", "neg_post", "neg_scoped_share", "dur_any", "dur_max_weeks",
         "dur_min_weeks", "dur_ago", "dur_vague", "dur_minus_required", "dur_meets_required",
         "dur_short_of_required", *(f"record:{t}" for t in RECORD_TYPES), "record:therapy",
         "record:imaging_order")  # fmt: skip


def passages(documents: Sequence, leaf, k: int) -> list[tuple[object, object]]:
    """The leaf's top-k (document, chunk) by BM25, best first: B1's and PolicyLens's setup."""
    from policylens.retrieval import BM25Index
    from policylens.retrieval.chunk import chunk_document
    from policylens.retrieval.hybrid import query_for

    docs = {d.document_id: d for d in documents}
    index = BM25Index([c for d in documents for c in chunk_document(d)])
    return [(docs[h.chunk.document_id], h.chunk) for h in index.search(query_for(leaf), k)]


def record_flags(documents: Sequence) -> dict[str, float]:
    """What the structured record holds: log(1 + count) of each resource kind, procedures that
    name therapy, and whether there is an imaging order."""
    kinds = [d.source.split("/")[0] for d in documents if d.kind == "fhir_resource"]
    therapy = sum(d.source.startswith("Procedure/") and bool(THERAPY.search(d.text))
                  for d in documents)  # fmt: skip
    order = any(d.source == "imaging_order" for d in documents)
    counts = {f"record:{t}": math.log1p(kinds.count(t)) for t in RECORD_TYPES}
    return {**counts, "record:therapy": math.log1p(therapy), "record:imaging_order": float(order)}


def dense(texts: Sequence[str], required: float | None, flags: Mapping[str, float]) -> list[float]:
    negs = [negex.features(t) for t in texts]
    row = {k: sum(n[k] for n in negs) for k in ("neg_cues", "neg_pre", "neg_post")}
    row["neg_scoped_share"] = statistics.fmean(n["neg_scoped_share"] for n in negs) if negs else 0.0
    dur = durations.features(" ".join(texts), required)
    for k in ("dur_max_weeks", "dur_min_weeks"):
        dur[k] = math.log1p(dur[k])
    v = dur["dur_minus_required"]
    dur["dur_minus_required"] = math.copysign(math.log1p(abs(v)), v)
    row.update(dur)
    row.update(flags)
    return [row[k] for k in DENSE]


@dataclass(frozen=True)
class LeafModel:
    tfidf: TfIdf
    model: logreg.Model
    required: float | None

    def vector(self, texts: Sequence[str], flags: Mapping[str, float]) -> np.ndarray:
        t = self.tfidf.transform([" ".join(texts)])[0]
        return np.concatenate([t, dense(texts, self.required, flags)])

    def to_json(self) -> dict:
        return {"tfidf": self.tfidf.to_json(), "model": self.model.to_json(),
                "required": self.required}  # fmt: skip

    @classmethod
    def from_json(cls, obj: dict) -> "LeafModel":
        return cls(TfIdf.from_json(obj["tfidf"]), logreg.Model.from_json(obj["model"]),
                   obj["required"])  # fmt: skip


def fit_leaf(examples: Sequence[tuple[Sequence[str], Mapping[str, float], str]], required,
             c: float, class_weight: str | None) -> LeafModel:  # fmt: skip
    """`examples`: (passage texts, record flags, silver status) per training case."""
    tfidf = TfIdf.fit([" ".join(t) for t, _, _ in examples], NGRAMS, max_features=MAX_FEATURES)
    stub = LeafModel(tfidf, None, required)  # type: ignore[arg-type]
    x = np.array([stub.vector(t, f) for t, f, _ in examples])
    model = logreg.fit(x, [s for _, _, s in examples], c=c, class_weight=class_weight,
                       classes=STATUSES)  # fmt: skip
    return LeafModel(tfidf, model, required)


@dataclass(frozen=True)
class Prediction:
    probs: dict[str, float]
    best: dict[str, object]  # status -> the SourceSpan of the passage pushing hardest to it

    @property
    def ranked(self) -> list[str]:
        return sorted(self.probs, key=lambda s: (-self.probs[s], STATUSES.index(s)))

    @property
    def margin(self) -> float:
        a, b = self.ranked[:2]
        return self.probs[a] - self.probs[b]


def predict_leaf(lm: LeafModel, hits: Sequence[tuple[object, object]],
                 flags: Mapping[str, float]) -> Prediction | None:  # fmt: skip
    """None when BM25 finds nothing in the chart."""
    if not hits:
        return None
    texts = [c.text for _, c in hits]
    p = lm.model.probs(lm.vector(texts, flags)[None, :])[0]
    probs = {s: float(p[i]) for i, s in enumerate(lm.model.classes)}
    # each passage alone, scored towards each status: the one pushing hardest is its evidence
    alone = np.array([lm.vector([t], flags) for t in texts]) @ lm.model.coef
    best = {s: hits[int(np.argmax(alone[:, i]))] for i, s in enumerate(lm.model.classes)}
    return Prediction(probs, {s: d.span(c.start, c.end) for s, (d, c) in best.items()})


class Model:
    """The F3/classical model the hook calls: `name` and `read(chart, tree)`."""

    def __init__(self, obj: dict, sha256: str = ""):
        if obj.get("version") != F3_VERSION:
            raise ValueError(f"a {obj.get('version')} model, not {F3_VERSION}")
        self.name = F3_VERSION
        self.sha256 = sha256
        self.k = int(obj["settings"]["k"])
        self.margin = float(obj["margin"]) if obj.get("margin") is not None else None
        self.leaves = {cid: LeafModel.from_json(v) for cid, v in obj["leaves"].items()}
        self._cache: dict[str, dict[str, Prediction | None]] = {}

    def predictions(self, chart, tree) -> dict[str, Prediction | None]:
        """Each modeled leaf's prediction for the chart, computed once per case."""
        if chart.case_id not in self._cache:
            flags = record_flags(chart.documents)
            leaves = {leaf.id: leaf for leaf in tree.leaves()}
            self._cache[chart.case_id] = {
                cid: predict_leaf(lm, passages(chart.documents, leaves[cid], self.k), flags)
                for cid, lm in self.leaves.items()}  # fmt: skip
        return self._cache[chart.case_id]

    def read(self, chart, tree) -> dict[str, list]:
        from policylens.baselines.classical import Reading

        if self.margin is None:
            raise ValueError(f"{self.name} has no margin yet: draw its curve on validation first")
        out = {}
        for cid, pred in self.predictions(chart, tree).items():
            if pred is None:
                continue  # nothing to read: NOT_DOCUMENTED
            top, sure = pred.ranked[0], pred.margin >= self.margin
            if top == "NOT_DOCUMENTED" and sure:
                continue
            said = top if top != "NOT_DOCUMENTED" else pred.ranked[1]
            out[cid] = [Reading(span=pred.best[said], stance=STANCE[said],
                                accepted=sure and top != "NOT_DOCUMENTED",
                                score=pred.probs[said])]  # fmt: skip
        return out


def model(path: Path | None = None) -> Model:
    """The factory `--classical policylens.classical.f3:model` calls: the frozen model file,
    or `--classical-arg`'s."""
    path = Path(path) if path is not None else MODEL_FILE
    raw = path.read_bytes()
    return Model(json.loads(raw), hashlib.sha256(raw).hexdigest())


# --- the 12 trials and the margin -----------------------------------------------------------


def point_name(c: float, class_weight: str | None, k: int) -> str:
    return f"C{c:g}-{'bal' if class_weight else 'none'}-k{k}"


def macro_f1(gold: Sequence[str], pred: Sequence[str]) -> float:
    """Over the statuses gold or the prediction uses."""
    used = [s for s in STATUSES if s in gold or s in pred]
    f1s = []
    for s in used:
        tp = sum(g == s and p == s for g, p in zip(gold, pred, strict=True))
        fp = sum(g != s and p == s for g, p in zip(gold, pred, strict=True))
        fn = sum(g == s and p != s for g, p in zip(gold, pred, strict=True))
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0.0)
    return statistics.fmean(f1s) if f1s else 0.0


def _labels(labels) -> dict[tuple[str, str], str]:
    return {(x.case_id, x.criterion_id): x.status for x in labels}


def _inputs(cases, tree, k: int) -> dict[str, dict]:
    """Per case: record flags, and per automatable leaf its top-k passages."""
    from policylens.decide import ALWAYS_ESCALATE

    leaves = [lf for lf in tree.leaves() if lf.type not in ALWAYS_ESCALATE]
    return {c.case_id: {"flags": record_flags(c.documents),
                        "hits": {lf.id: passages(c.documents, lf, k) for lf in leaves}}
            for c in cases}  # fmt: skip


def model_object(fitted: dict[str, LeafModel], point: str, seed: int, c, cw, k,
                 margin: float | None = None) -> dict:  # fmt: skip
    return {"version": F3_VERSION, "point": point, "seed": seed,
            "settings": {"C": c, "class_weight": cw, "k": k, "ngrams": NGRAMS,
                         "max_features": MAX_FEATURES},
            "features": {"dense": list(DENSE)}, "margin": margin,
            "logreg": {"version": logreg.LOGREG_VERSION, "iterations": logreg.ITERATIONS},
            "leaves": {cid: lm.to_json() for cid, lm in sorted(fitted.items())}}  # fmt: skip


def trials(train_cases, val_cases, silver, tree, seeds: Sequence[int]) -> tuple[dict, dict]:
    """The 12 points × seeds on silver train, scored on validation's silver cases; select's
    choice is returned as a model object without a margin."""
    from policylens.decide import ALWAYS_ESCALATE
    from policylens.train import finetune

    leaves = [lf for lf in tree.leaves() if lf.type not in ALWAYS_ESCALATE]
    lab = _labels(silver)
    runs, kept, inputs = [], {}, {}
    for k in KS:
        inputs[k] = (_inputs(train_cases, tree, k), _inputs(val_cases, tree, k))
    for seed in seeds:
        rng = random.Random(seed)
        sample = [train_cases[rng.randrange(len(train_cases))] for _ in train_cases]
        for c in CS:
            for cw in CLASS_WEIGHTS:
                for k in KS:
                    tr, va = inputs[k]
                    fitted, f1s = {}, {}
                    for lf in leaves:
                        req = durations.required_weeks(lf.claim)
                        ex = [([ch.text for _, ch in tr[x.case_id]["hits"][lf.id]],
                               tr[x.case_id]["flags"], lab[(x.case_id, lf.id)])
                              for x in sample
                              if lab.get((x.case_id, lf.id)) in STATUSES]  # fmt: skip
                        fitted[lf.id] = lm = fit_leaf(ex, req, c, cw)
                        g, p = [], []
                        for v in val_cases:
                            if lab.get((v.case_id, lf.id)) not in STATUSES:
                                continue
                            pred = predict_leaf(lm, va[v.case_id]["hits"][lf.id],
                                                va[v.case_id]["flags"])  # fmt: skip
                            g.append(lab[(v.case_id, lf.id)])
                            p.append(pred.ranked[0] if pred else "NOT_DOCUMENTED")
                        f1s[lf.id] = macro_f1(g, p)
                    point = point_name(c, cw, k)
                    score = statistics.fmean(f1s.values())
                    runs.append({"name": f"{point}-s{seed}", "point": point,
                                 "val": {"macro_f1": score, "per_leaf": f1s},
                                 "config": {"seed": seed, "lr": c,
                                            "class_weighting": cw is not None, "epochs": k,
                                            "C": c, "class_weight": cw, "k": k}})  # fmt: skip
                    kept[(point, seed)] = fitted
                    print(f"  {point} s{seed}: mean leaf macro-F1 {score:.4f}")
    chosen = finetune.select(runs)
    cfg = next(r for r in runs if r["name"] == chosen["median_run"])["config"]
    obj = model_object(kept[(chosen["point"], chosen["median_seed"])], chosen["point"],
                       chosen["median_seed"], cfg["C"], cfg["class_weight"], cfg["k"])  # fmt: skip
    record = {"version": F3_VERSION, "seeds": list(seeds),
              "grid": {"C": list(CS), "class_weight": list(CLASS_WEIGHTS), "k": list(KS)},
              "selection_rule": "best mean silver-validation score over the seeds (the mean "
                                "over automatable leaves of the macro-F1 over the three "
                                "statuses), then its median seed (train.finetune.select)",
              "train_cases": len(train_cases), "val_cases": len(val_cases),
              "runs": runs, "selection": chosen}  # fmt: skip
    return obj, record


def approvals(m: Model, cases, outcomes: Mapping[str, str], tree,
              red_flags) -> tuple[int, list[str]]:  # fmt: skip
    """How many cases the system auto-approves, and those whose label-derived outcome isn't
    AUTO_APPROVE: its false approvals."""
    from policylens.baselines.classical import decide_case

    approved = [c.case_id for c in cases
                if decide_case(c, tree, m, red_flags=red_flags, commit=CURVE_COMMIT).outcome
                == "AUTO_APPROVE"]  # fmt: skip
    return len(approved), [cid for cid in approved if outcomes[cid] != "AUTO_APPROVE"]


def choose_margin(m: Model, pools: Mapping[str, tuple], tree, red_flags) -> tuple[float, list]:
    """The smallest margin with no false approval in any pool (`pools`: name -> (cases,
    label-derived outcomes)). The candidates are 0 and every margin the model gives on the
    pools' leaves, nudged just above, since a margin at least the threshold is accepted."""
    from policylens.baselines.classical import chart_of

    seen = {0.0}
    for cases, _ in pools.values():
        for c in cases:
            for pred in m.predictions(chart_of(c), tree).values():
                if pred is not None:
                    seen.add(min(1.0, pred.margin + 1e-9))
    curve = []
    for t in [*sorted(seen), 1.0 + 1e-9]:
        m.margin = t
        res = {name: approvals(m, cases, out, tree, red_flags)
               for name, (cases, out) in pools.items()}  # fmt: skip
        curve.append({"margin": t, "approved": {k: n for k, (n, _) in res.items()},
                      "false_approvals": {k: fa for k, (_, fa) in res.items()}})  # fmt: skip
        if not any(fa for _, fa in res.values()):
            return t, curve
    raise AssertionError("a margin above 1 accepts nothing, so it approves nothing")


def main(argv: Sequence[str] | None = None) -> int:
    from policylens import config
    from policylens.data import cases as case_io
    from policylens.eval import runner
    from policylens.eval.derive import derive_outcomes
    from policylens.labels.agreement import read_labels
    from policylens.schemas import CriteriaTree
    from policylens.train import finetune

    ap = argparse.ArgumentParser(description="F3/classical: the 12 trials, then the margin")
    ap.add_argument("--model-out", type=Path, default=MODEL_FILE)
    ap.add_argument("--trials-out", type=Path, default=TRIALS_FILE)
    a = ap.parse_args(argv)
    tree = CriteriaTree.model_validate_json(
        (config.CRITERIA_DIR / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    runner.check_frozen(tree, None, runner.FROZEN)
    red_flags = json.loads((config.CRITERIA_DIR / "red_flags.v1.json").read_text())["red_flags"]
    train_cases = case_io.read_cases(case_io.dev_path("train"))
    val = case_io.read_cases(case_io.dev_path("validation"))
    val_silver = [c for c in val if c.pool == "silver"]
    val_gold = [c for c in val if c.pool == "gold"]
    silver = read_labels(config.SILVER_DEV)
    gold = [x for x in read_labels(config.GOLD_DEV) if x.case_id in {c.case_id for c in val_gold}]
    obj, record = trials(train_cases, val_silver, silver, tree, finetune.SEEDS)
    m = Model(obj)
    pools = {
        "silver": (val_silver, derive_outcomes(
            tree, [x for x in silver if x.case_id in {c.case_id for c in val_silver}],
            red_flags=red_flags)),
        "gold": (val_gold, derive_outcomes(tree, gold, red_flags=red_flags)),
    }  # fmt: skip
    margin, curve = choose_margin(m, pools, tree, red_flags)
    obj["margin"] = margin
    record["margin_rule"] = (
        "the smallest margin at which neither silver nor gold validation "
        "has a false approval (Track C, Nov 15; like D-055)"
    )
    record["margin"], record["margin_curve"] = margin, curve
    for path, o in ((a.model_out, obj), (a.trials_out, record)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(o, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    last = curve[-1]
    print(
        f"chosen {record['selection']['median_run']}; margin {margin:.6f}: approves "
        f"{last['approved']} with no false approval; wrote {a.model_out.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
