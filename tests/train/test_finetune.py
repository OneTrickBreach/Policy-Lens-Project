"""C10.3's grid, weights, scores and selection rule: pure Python, no torch needed."""

import pytest

from policylens.train import finetune as ft


def test_the_grid_is_card_f2s_twelve_points_times_three_seeds():
    g = ft.grid()
    assert len(g) == 36 and len({c.name for c in g}) == 36
    assert {c.point for c in g} == {
        f"lr{lr:.0e}-w{w}-e{e}" for lr in (1e-5, 2e-5, 3e-5) for w in ("on", "off") for e in (3, 5)
    }
    assert {c.seed for c in g} == set(ft.SEEDS)


def test_class_weights_are_inverse_frequency_in_label_order():
    w = ft.class_weights(["entailment"] * 2 + ["neutral"] * 4 + ["contradiction"] * 6)
    assert w == pytest.approx([12 / 6, 12 / 12, 12 / 18])
    assert ft.class_weights(["neutral"]) == [1.0, 1 / 3, 1.0]  # absent classes weigh 1


def test_scores_are_macro_f1_over_the_three_labels():
    gold = ["entailment", "entailment", "neutral", "contradiction"]
    pred = ["entailment", "neutral", "neutral", "contradiction"]
    s = ft.scores(gold, pred)
    assert s["per_label"]["entailment"] == {"precision": 1.0, "recall": 0.5,
                                            "f1": pytest.approx(2 / 3), "support": 2}  # fmt: skip
    assert s["per_label"]["neutral"]["f1"] == pytest.approx(2 / 3)
    assert s["macro_f1"] == pytest.approx((2 / 3 + 2 / 3 + 1) / 3)
    assert s["accuracy"] == 0.75
    with pytest.raises(ValueError):
        ft.scores(gold, pred[:2])


def _run(point_cfg: ft.TrainConfig, f1: float) -> dict:
    from dataclasses import asdict

    return {"name": point_cfg.name, "point": point_cfg.point, "config": asdict(point_cfg),
            "val": {"macro_f1": f1}}  # fmt: skip


def test_selection_by_mean_and_median():
    a = [ft.TrainConfig(1e-5, False, 3, s) for s in (1, 2, 3)]
    b = [ft.TrainConfig(2e-5, False, 3, s) for s in (1, 2, 3)]
    runs = [_run(c, f) for c, f in zip(a, (0.80, 0.81, 0.82), strict=True)]
    runs += [_run(c, f) for c, f in zip(b, (0.95, 0.70, 0.85), strict=True)]
    chosen = ft.select(runs)
    assert chosen["point"] == b[0].point  # mean 0.8333 beats 0.81
    assert chosen["median_seed"] == 3  # b's seeds score 0.95, 0.70, 0.85: the median is 0.85


def test_ties_go_to_the_simpler_point():
    simple = [ft.TrainConfig(2e-5, False, 3, s) for s in (1, 2)]
    longer = [ft.TrainConfig(1e-5, True, 5, s) for s in (1, 2)]
    runs = [_run(c, 0.9) for c in simple + longer]
    assert ft.select(runs)["point"] == simple[0].point


def test_every_point_needs_the_same_seeds():
    runs = [_run(ft.TrainConfig(1e-5, False, 3, 1), 0.9),
            _run(ft.TrainConfig(2e-5, False, 3, 2), 0.9)]  # fmt: skip
    with pytest.raises(ValueError, match="different seeds"):
        ft.select(runs)


def test_c10_3s_committed_selection_is_what_select_still_gives():
    # The neutral tie key (Track B's review, Nov 15) leaves the default untouched.
    import json

    from policylens.config import RESULTS_DIR

    grid = RESULTS_DIR / "2026-11-15-c10.3-verifier-v1"
    runs = [json.loads(x) for x in (grid / "runs.jsonl").read_text(encoding="utf-8").splitlines()
            if x.strip()]  # fmt: skip
    committed = json.loads((grid / "selection.json").read_text(encoding="utf-8"))
    chosen = ft.select(runs)
    assert {k: chosen[k] for k in ("point", "median_seed", "median_run", "table")} == {
        k: committed[k] for k in ("point", "median_seed", "median_run", "table")}  # fmt: skip


def test_another_row_passes_its_own_simplicity_key():
    # A classical grid: C x class weight, no lr or epochs. Ties go to the smaller C.
    def run(c, weight, seed, f1):
        point = f"C{c}-{weight}"
        return {"name": f"{point}-s{seed}", "point": point, "val": {"macro_f1": f1},
                "config": {"C": c, "class_weight": weight, "seed": seed}}  # fmt: skip

    runs = [run(c, w, s, 0.9) for c in (10.0, 0.1) for w in ("balanced", "none") for s in (1, 2)]
    chosen = ft.select(runs, simpler=lambda cfg: (cfg["C"], cfg["class_weight"] != "none"))
    assert chosen["point"] == "C0.1-none"
    assert chosen["table"][0]["settings"] == {"C": 0.1, "class_weight": "none"}
    with pytest.raises(KeyError):
        ft.select(runs)  # the default key is DeBERTa's grid's, which these configs lack
