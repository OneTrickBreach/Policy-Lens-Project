"""F2/classical (card F2's classical row) on the pipeline fixture only: never real case text."""

import json

import pytest

from policylens.classical import f2
from policylens.data.notes.templates import CATALOG
from policylens.verify.nli import LABELS, CheckedScorer
from tests.fixtures import pipeline as fx

CLAIM = "The patient completed at least four weeks of conservative management."


def _silver():
    return [x.model_copy(update={"annotator": "silver:notes-v6"}) for x in fx.gold()]


def _pairs(seed=1):
    from policylens.train import verifier_data

    pairs, _ = verifier_data.training_pairs(fx.cases(), _silver(), fx.TREE, seed=seed)
    return pairs


def test_every_cue_comes_from_a_train_template():
    partition = {t.id: t.partition for t in CATALOG}
    assert {partition[t] for t in f2.TRAIN_CUES.values()} == {"train"}


def _row(premise, claim=CLAIM):
    return dict(zip(f2.DENSE, f2.dense(premise, claim, 0.0), strict=True))


def test_a_negated_claim_word_and_a_short_duration_show_in_the_features():
    neg = _row("No physical therapy or conservative management so far.")
    assert neg["claim_negated_share"] == 1.0 and neg["neg_cues"] >= 1
    short = _row("Two weeks of conservative management.")
    assert short["dur_short_of_required"] == 1 and short["dur_minus_required"] < 0
    long = _row("Ten weeks of conservative management.")
    assert long["dur_meets_required"] == 1 and long["dur_minus_required"] > 0
    assert _row("Did stretches for a while.")["cue:for a while"] == 1
    assert _row("Did stretches for a while.")["dur_vague"] == 1  # vague, and VD-02's cue too


def test_overlap_and_jaccard_are_over_content_words():
    r = _row("conservative management completed", "conservative management")
    assert r["overlap"] == 1.0 and r["jaccard"] == pytest.approx(2 / 3)


def test_tfidf_is_unit_length_and_ignores_unseen_words():
    t = f2.TfIdf.fit(["back pain", "leg pain", "back stiffness"], 2, min_df=1)
    m = t.transform(["back pain", "zzz"])
    assert m[0] @ m[0] == pytest.approx(1.0) and not m[1].any()
    assert "back pain" in t.vocab and f2.TfIdf.from_json(t.to_json()).vocab == t.vocab


def _scorer(tmp_path, c=1.0, cw=None, n=1):
    feat, model = f2.train_one(_pairs(), c, cw, n)
    obj = {"version": f2.F2_VERSION, "point": f2.point_name(c, cw, n), "seed": 1,
           "settings": {}, "tfidf": feat.tfidf.to_json(), "claims": list(feat.claims),
           "features": feat.names(), "model": model.to_json(), "logreg": {}}  # fmt: skip
    path = tmp_path / "m.json"
    path.write_text(json.dumps(obj))
    return path


def test_the_scorer_is_a_plain_nli_scorer_that_passes_the_hooks_check(tmp_path):
    s = CheckedScorer(f2.scorer(_scorer(tmp_path)))
    assert s.name.startswith("classical-f2-v1/C1-none-ng1-s1@")
    rows = s.probs([("Completed six weeks of physical therapy.", CLAIM), ("zzz", CLAIM)])
    assert [set(r) for r in rows] == [set(LABELS)] * 2
    assert all(sum(r.values()) == pytest.approx(1) for r in rows)
    assert s.probs([]) == []


def test_the_scorer_is_deterministic(tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    a, b = _scorer(tmp_path / "a"), _scorer(tmp_path / "b")
    assert a.read_bytes() == b.read_bytes()


def test_a_wrong_model_file_is_refused(tmp_path):
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"version": "other"}))
    with pytest.raises(ValueError, match="not classical-f2-v1"):
        f2.scorer(path)


def test_the_trials_run_the_grid_and_select_like_the_deep_row():
    cases = fx.cases()
    model_obj, record = f2.trials(cases, cases, _silver(), fx.TREE, seeds=(1, 2))
    assert len(record["runs"]) == 12 * 2
    assert {r["point"] for r in record["runs"]} == {
        f2.point_name(c, w, n) for c in f2.CS for w in f2.CLASS_WEIGHTS for n in f2.NGRAMS
    }
    chosen = record["selection"]
    assert model_obj["point"] == chosen["point"] and model_obj["seed"] == chosen["median_seed"]
    best = chosen["table"][0]["mean_macro_f1"]
    assert all(t["mean_macro_f1"] <= best for t in chosen["table"])


def test_ties_go_to_the_simpler_point():
    from policylens.train import finetune

    val = {"macro_f1": 0.5}
    runs = [
        f2.run_record(f2.point_name(c, w, n), c, w, n, s, val)
        for c in f2.CS
        for w in f2.CLASS_WEIGHTS
        for n in f2.NGRAMS
        for s in (1, 2, 3)
    ]
    assert finetune.select(runs)["point"] == "C0.1-none-ng1"
