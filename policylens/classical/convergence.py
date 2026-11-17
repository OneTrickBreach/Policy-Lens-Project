"""Convergence of the classical rows' fits (Track C's note on the shared PR, #45), measured
from outside `logreg.py`, which stays as it is:

    uv run python -m policylens.classical.convergence f2      # or f3, f1

For the row's chosen setting, and for each C on its grid at the chosen class weight,
n-grams or k, and seed, it refits on the row's own training data and reports:
- **the final gradient norm** of the objective (`logreg.objective`, the same formula as the
  fit's), beside the norm at the start, zero weights;
- **the objective's change over the last 100 steps:** the fit is deterministic from zero, so
  `logreg.fit(..., iterations=N - 100)` is the fit's own iterate 100 steps before the end,
  where N is the row's step count, read from its model file (`"logreg": {"iterations"}`).

**Converged** (fixed before any row was measured): the final gradient norm is at most 1e-3 of
the norm at the start, and the objective moved by less than 1e-6 of itself over the last 100
steps. Each refit of the chosen setting must also equal the frozen model's weights, or the
report is of a different fit and the script stops.

The report goes to `models/<row>_convergence.v1.json`, beside the row's trials record. It is a
record of the fits, not a row file. Never dev-test (D-042) or the holdout (D-008).
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from policylens.classical import logreg

TAIL = 100
GRAD_RATIO = 1e-3
OBJECTIVE_RATIO = 1e-6
MODEL_DIR = Path(__file__).parent / "models"


def gradient(model: logreg.Model, x: np.ndarray, y: Sequence[str], *, c: float,
             class_weight: str | None) -> np.ndarray:  # fmt: skip
    """The gradient of `logreg.objective` at `model`, intercepts included (unpenalized)."""
    x = np.asarray(x, dtype=np.float64)
    index = {k: i for i, k in enumerate(model.classes)}
    target = np.zeros((len(y), len(model.classes)))
    target[np.arange(len(y)), [index[v] for v in y]] = 1.0
    s = logreg.sample_weights(y, model.classes, class_weight)
    n = float(s.sum())
    xa = np.hstack([x, np.ones((x.shape[0], 1))])
    w = np.vstack([model.coef, model.intercept[None, :]])
    penalty = np.ones(xa.shape[1])
    penalty[-1] = 0.0
    p = logreg.softmax(xa @ w)
    return xa.T @ ((p - target) * s[:, None]) / n + penalty[:, None] * w / (c * n)


def report(x: np.ndarray, y: Sequence[str], *, c: float, class_weight: str | None,
           classes: Sequence[str],
           iterations: int = logreg.ITERATIONS) -> tuple[dict, logreg.Model]:  # fmt: skip
    """One fit's convergence, and the fit itself, at `iterations` steps."""
    kw = {"c": c, "class_weight": class_weight, "classes": classes}
    full = logreg.fit(x, y, iterations=iterations, **kw)
    early = logreg.fit(x, y, iterations=iterations - TAIL, **kw)
    zero = logreg.Model(tuple(classes), np.zeros_like(full.coef), np.zeros_like(full.intercept))
    obj = logreg.objective(full, x, y, c=c, class_weight=class_weight)
    change = logreg.objective(early, x, y, c=c, class_weight=class_weight) - obj
    g = float(np.linalg.norm(gradient(full, x, y, c=c, class_weight=class_weight)))
    g0 = float(np.linalg.norm(gradient(zero, x, y, c=c, class_weight=class_weight)))
    out = {
        "samples": int(np.asarray(x).shape[0]),
        "features": int(np.asarray(x).shape[1]),
        "iterations": iterations,
        "objective": obj,
        "objective_change_last_100": change,
        "grad_norm": g,
        "grad_norm_at_start": g0,
        "grad_ratio": g / g0 if g0 else 0.0,
    }
    out["converged"] = out["grad_ratio"] <= GRAD_RATIO and abs(change) < OBJECTIVE_RATIO * abs(obj)
    return out, full


def _same(fit: logreg.Model, frozen: dict) -> None:
    stored = logreg.Model.from_json(frozen)
    same = np.array_equal(fit.coef, stored.coef) and np.array_equal(fit.intercept, stored.intercept)
    if not same:
        raise AssertionError("the refit isn't the frozen model: this would report another fit")


def _row_f2() -> list[dict]:
    from policylens import config
    from policylens.classical import f2
    from policylens.data import cases as case_io
    from policylens.labels.agreement import read_labels
    from policylens.schemas import CriteriaTree
    from policylens.train import verifier_data
    from policylens.verify.nli import LABELS

    frozen = json.loads(f2.MODEL_FILE.read_text(encoding="utf-8"))
    st, seed = frozen["settings"], frozen["seed"]
    tree = CriteriaTree.model_validate_json(
        (config.CRITERIA_DIR / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    silver = read_labels(config.SILVER_DEV)
    pairs, _ = verifier_data.training_pairs(case_io.read_cases(case_io.dev_path("train")), silver,
                                            tree, seed=seed)  # fmt: skip
    feat = f2.Featurizer.fit([p.premise for p in pairs], [p.hypothesis for p in pairs],
                             st["ngrams"])  # fmt: skip
    x = feat.matrix([(p.premise, p.hypothesis) for p in pairs])
    y = [p.label for p in pairs]
    rows = []
    for c in f2.CS:
        r, fit = report(
            x,
            y,
            c=c,
            class_weight=st["class_weight"],
            classes=LABELS,
            iterations=frozen["logreg"]["iterations"],
        )
        chosen = c == st["C"]
        if chosen:
            _same(fit, frozen["model"])
        rows.append({"fit": f2.point_name(c, st["class_weight"], st["ngrams"]), "seed": seed,
                     "chosen": chosen, **r})  # fmt: skip
    return rows


def _row_f3() -> list[dict]:
    import random

    from policylens import config
    from policylens.classical import durations, f3
    from policylens.data import cases as case_io
    from policylens.decide import ALWAYS_ESCALATE
    from policylens.labels.agreement import read_labels
    from policylens.schemas import CriteriaTree

    frozen = json.loads(f3.MODEL_FILE.read_text(encoding="utf-8"))
    st, seed = frozen["settings"], frozen["seed"]
    tree = CriteriaTree.model_validate_json(
        (config.CRITERIA_DIR / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    lab = f3._labels(read_labels(config.SILVER_DEV))
    train = case_io.read_cases(case_io.dev_path("train"))
    inputs = f3._inputs(train, tree, st["k"])
    rng = random.Random(seed)  # the trials' bootstrap for this seed (f3.trials)
    sample = [train[rng.randrange(len(train))] for _ in train]
    rows = []
    for lf in [lf for lf in tree.leaves() if lf.type not in ALWAYS_ESCALATE]:
        ex = [([ch.text for _, ch in inputs[x.case_id]["hits"][lf.id]], inputs[x.case_id]["flags"],
               lab[(x.case_id, lf.id)])
              for x in sample if lab.get((x.case_id, lf.id)) in f3.STATUSES]  # fmt: skip
        req = durations.required_weeks(lf.claim)
        tfidf = f3.TfIdf.fit([" ".join(t) for t, _, _ in ex], f3.NGRAMS,
                             max_features=f3.MAX_FEATURES)  # fmt: skip
        stub = f3.LeafModel(tfidf, None, req)  # type: ignore[arg-type]
        x = np.array([stub.vector(t, f) for t, f, _ in ex])
        y = [s for _, _, s in ex]
        for c in f3.CS:
            r, fit = report(
                x,
                y,
                c=c,
                class_weight=st["class_weight"],
                classes=f3.STATUSES,
                iterations=frozen["logreg"]["iterations"],
            )
            chosen = c == st["C"]
            if chosen:
                _same(fit, frozen["leaves"][lf.id]["model"])
            rows.append({"fit": f"{lf.id} {f3.point_name(c, st['class_weight'], st['k'])}",
                         "seed": seed, "chosen": chosen, **r})  # fmt: skip
    return rows


def _row_f1() -> list[dict]:
    from policylens.classical import f1

    frozen = json.loads(f1.MODEL_FILE.read_text(encoding="utf-8"))
    st = frozen["settings"]
    val, gold, _, _ = f1.validation_set()  # groups 3-5 only: the chosen model's training data
    _, x = f1.design(val, st["ngrams"])
    rows = []
    for c in f1.CS:
        r, fit = report(
            x,
            gold,
            c=c,
            class_weight=st["class_weight"],
            classes=f1.CLASSES,
            iterations=frozen["logreg"]["iterations"],
        )
        chosen = c == st["C"]
        if chosen:
            _same(fit, frozen["model"])
        rows.append({"fit": f1.point_name(c, st["class_weight"], st["ngrams"]), "seed": None,
                     "chosen": chosen, **r})  # fmt: skip
    return rows


ROWS = {"f1": _row_f1, "f2": _row_f2, "f3": _row_f3}


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("row", choices=sorted(ROWS))
    a = ap.parse_args(argv)
    rows = ROWS[a.row]()
    record = {"row": a.row, "logreg": logreg.LOGREG_VERSION, "tail": TAIL,
              "rule": f"converged: final gradient norm <= {GRAD_RATIO:g} x the norm at zero "
                      f"weights, and |objective change over the last {TAIL} steps| < "
                      f"{OBJECTIVE_RATIO:g} x the objective",
              "fits": rows}  # fmt: skip
    out = MODEL_DIR / f"{a.row}_convergence.v1.json"
    out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                   newline="\n")  # fmt: skip
    for r in rows:
        print(
            f"{'*' if r['chosen'] else ' '} {r['fit']:<40} grad {r['grad_norm']:.2e} "
            f"(x{r['grad_ratio']:.1e} of start)  d-obj/100 {r['objective_change_last_100']:.2e}"
            f"  obj {r['objective']:.5f}  {'converged' if r['converged'] else 'NOT converged'}"
        )
    print(f"wrote {out}")
    return 0 if all(r["converged"] for r in rows if r["chosen"]) else 1


if __name__ == "__main__":
    sys.exit(main())
