"""Agreement (B7.2): kappa against hand computations, and what the team has to settle."""

from datetime import date
from pathlib import Path

import pytest

from policylens.labels import agreement as ag
from policylens.schemas import GoldLabel, LabeledSpan
from tests.fixtures import pipeline as fx

DAY = date(2026, 11, 1)


def _lab(case, crit, status, who, evidence=(), **kw):
    return GoldLabel(case_id=case, criterion_id=crit, status=status, evidence=list(evidence),
                     annotator=who, labeled_on=DAY, **kw)  # fmt: skip


def _table(crit, a, b, names=("ta", "tb")):
    return [_lab(f"c{i}", crit, s, names[0]) for i, s in enumerate(a)] + [
        _lab(f"c{i}", crit, s, names[1]) for i, s in enumerate(b)
    ]


def test_kappa_matches_a_hand_computation():
    a = ["MET"] * 5 + ["NOT_MET"] * 5
    b = ["MET"] * 4 + ["NOT_MET"] + ["NOT_MET"] * 4 + ["MET"]
    p_o, k = ag.cohen_kappa(a, b)  # p_o = 0.8, p_e = 0.5*0.5 + 0.5*0.5 = 0.5
    assert p_o == pytest.approx(0.8) and k == pytest.approx(0.6)


def test_one_shared_status_throughout_gives_no_kappa_never_one():
    p_o, k = ag.cohen_kappa(["MET"] * 6, ["MET"] * 6)
    assert p_o == 1.0 and k is None
    assert ag.cohen_kappa(["MET", "NOT_MET"] * 3, ["MET", "NOT_MET"] * 3)[1] == pytest.approx(1)


def test_not_met_against_not_documented_is_a_disagreement():
    p_o, k = ag.cohen_kappa(["NOT_MET", "MET"], ["NOT_DOCUMENTED", "MET"])
    assert p_o == 0.5 and k is not None and k < 1


def test_below_threshold_is_flagged_and_exactly_threshold_is_not():
    low = _table("X.low", ["MET"] * 5 + ["NOT_MET"] * 5,
                 ["MET"] * 4 + ["NOT_MET"] * 5 + ["MET"])  # fmt: skip
    # n = 20, 3 disagreements, margins 10/10 and 9/11: p_e = 0.5, p_o = 0.85, kappa = 0.70
    a = ["MET"] * 10 + ["NOT_MET"] * 10
    b = ["NOT_MET"] * 2 + ["MET"] * 8 + ["MET"] + ["NOT_MET"] * 9
    edge = _table("X.edge", a, b)
    r = ag.kappa_report(low + edge)
    assert r["X.low"]["mean_kappa"] == 0.6 and r["X.low"]["below_threshold"]
    assert r["X.edge"]["mean_kappa"] == 0.7 and not r["X.edge"]["below_threshold"]


def test_kappa_is_pairwise_and_averaged():
    a = ["MET", "NOT_MET"] * 3
    labels = _table("X.c", a, a) + [_lab(f"c{i}", "X.c", "MET", "tc") for i in range(6)]
    r = ag.kappa_report(labels)["X.c"]
    assert [p["pair"] for p in r["pairs"]] == [["ta", "tb"], ["ta", "tc"], ["tb", "tc"]]
    assert r["pairs"][0]["kappa"] == 1.0
    assert r["pairs"][1]["kappa"] == 0.0 and r["mean_kappa"] == round(1 / 3, 4)


def test_silver_labels_are_ignored():
    labels = _table("X.c", ["MET", "NOT_MET"], ["MET", "NOT_MET"])
    labels += [_lab("c0", "X.c", "NOT_MET", "silver:notes-v6")]
    r = ag.kappa_report(labels)["X.c"]
    assert [p["pair"] for p in r["pairs"]] == [["ta", "tb"]]
    assert ag.to_settle(labels)["status_disagreements"] == []


def test_an_adjudicated_label_is_not_a_labeler_in_kappa():
    labels = _table("X.c", ["MET", "NOT_MET"], ["MET", "NOT_DOCUMENTED"])
    labels.append(_lab("c1", "X.c", "NOT_MET", "team", adjudicated=True, adjudicator="team"))
    r = ag.kappa_report(labels)["X.c"]
    assert [p["pair"] for p in r["pairs"]] == [["ta", "tb"]] and r["units"] == 2


def test_a_leaf_nobody_shared_is_listed_with_the_tree():
    labels = _table(fx.RED, ["MET", "NOT_MET"], ["MET", "NOT_MET"])
    r = ag.kappa_report(labels, fx.TREE)
    assert r[fx.CONSERVATIVE]["no_shared_units"] and not r[fx.RED]["no_shared_units"]


def _ev(case, crit, quote_index=0):
    doc = next(c for c in fx.cases() if c.case_id == case).documents[0]
    quote = fx.CASES[case][1][crit][1][quote_index][1]
    start = doc.text.index(quote)
    return LabeledSpan(span=doc.span(start, start + len(quote)), stance="SUPPORTS",
                       support="ENTAILED")  # fmt: skip


def test_status_disagreements_are_listed_unless_adjudicated():
    labels = [_lab("k1", "X.c", "NOT_MET", "tb"), _lab("k1", "X.c", "NOT_DOCUMENTED", "ta")]
    s = ag.to_settle(labels)
    assert s["status_disagreements"] == [{"case_id": "k1", "criterion_id": "X.c",
                                          "statuses": {"ta": "NOT_DOCUMENTED",
                                                       "tb": "NOT_MET"}}]  # fmt: skip
    labels.append(_lab("k1", "X.c", "NOT_MET", "team-adj", adjudicated=True, adjudicator="team"))
    assert ag.to_settle(labels)["status_disagreements"] == []


def test_span_differences_name_whose_spans_the_eval_uses():
    case, crit = "fx-01-clean", fx.CONSERVATIVE
    ev = _ev(case, crit)
    same = [_lab(case, crit, "MET", "tb", [ev]), _lab(case, crit, "MET", "ta", [ev])]
    assert ag.to_settle(same)["span_differences"] == []
    differ = [_lab(case, crit, "MET", "tb", [ev]), _lab(case, crit, "MET", "ta", [])]
    [d] = ag.to_settle(differ)["span_differences"]
    assert d["used"] == "ta"  # sorts first: derive.py takes ta's (empty) spans
    assert list(d["only"]) == ["tb"] and d["only"]["tb"][0][0] == ev.span.document_id


def test_two_labels_by_one_annotator_for_one_unit_are_refused():
    with pytest.raises(ValueError, match="two labels by ta"):
        ag.units([_lab("k", "X.c", "MET", "ta"), _lab("k", "X.c", "MET", "ta")])


def test_a_holdout_named_path_is_refused():
    with pytest.raises(SystemExit, match="holdout"):
        ag.read_labels(Path("labels") / "silver_HOLDOUT_copy.jsonl")


def test_summary_marks_the_rubric_rewrites():
    labels = _table("X.low", ["MET"] * 5 + ["NOT_MET"] * 5,
                    ["MET"] * 4 + ["NOT_MET"] * 5 + ["MET"])  # fmt: skip
    report = {"kappa": ag.kappa_report(labels), "settle": ag.to_settle(labels)}
    text = ag.summary(report)
    assert "REWRITE RUBRIC" in text and "2 status disagreements" in text


def test_an_unblinded_annotators_pairs_and_entries_are_flagged():
    # D-033: tc saw the validation manifests. Their pairs are marked, the blind mean leaves
    # them out, and every entry they're part of names them.
    a = ["MET", "NOT_MET"] * 3
    labels = _table("X.c", a, a) + [_lab(f"c{i}", "X.c", "MET", "tc") for i in range(6)]
    r = ag.kappa_report(labels, unblinded=["tc"])["X.c"]
    assert [p.get("unblinded") for p in r["pairs"]] == [None, ["tc"], ["tc"]]
    assert r["mean_kappa"] == round(1 / 3, 4) and r["blind_mean_kappa"] == 1.0
    assert r["blind_below_threshold"] is False
    assert "blind_mean_kappa" not in ag.kappa_report(labels)["X.c"]
    [d] = [x for x in ag.to_settle(labels, ["tc"])["status_disagreements"] if x["case_id"] == "c1"]
    assert d["unblinded"] == ["tc"]
    case, crit = "fx-01-clean", fx.CONSERVATIVE
    ev = _ev(case, crit)
    [s] = ag.to_settle([_lab(case, crit, "MET", "ab", [ev]), _lab(case, crit, "MET", "tb", [])],
                       ["ab"])["span_differences"]  # fmt: skip
    # derive.py takes the first blind handle (C7.2), though "ab" sorts first
    assert s["used"] == "tb" and "used_unblinded" not in s and s["unblinded"] == ["ab"]
    [s] = ag.to_settle([_lab(case, crit, "MET", "ab", [ev]), _lab(case, crit, "MET", "ac", [])],
                       ["ab", "ac"])["span_differences"]  # fmt: skip
    assert s["used"] == "ab" and s["used_unblinded"] is True  # no blind annotator on the unit
    report = {"kappa": ag.kappa_report(labels, unblinded=["tc"]),
              "settle": ag.to_settle(labels, ["tc"]), "unblinded": ["tc"]}  # fmt: skip
    text = ag.summary(report)
    assert "ta/tc* (6, 0.0)" in text and "D-033" in text and "blind mean kappa" in text


def test_read_labels_refuses_guarded_paths_whatever_their_name(tmp_path, monkeypatch):
    # D-008: by name, by being one of config's guarded files, or by sitting in the guarded
    # directory. Paths are redirected to tmp_path; no real holdout file is touched.
    from policylens import config
    from policylens.labels import agreement as ag

    gold, cases_dir = tmp_path / "g" / "renamed.jsonl", tmp_path / "hold"
    monkeypatch.setattr(config, "GOLD_HOLDOUT", gold)
    monkeypatch.setattr(config, "CASES_HOLDOUT_DIR", cases_dir)
    for path in (tmp_path / "my_holdout.jsonl", gold, cases_dir / "any.jsonl"):
        with pytest.raises(SystemExit, match="never read"):
            ag.read_labels(path)
    ok = tmp_path / "dev.jsonl"
    ok.write_text("")
    assert ag.read_labels(ok) == []


def test_a_round_part_scores_its_cases_on_the_rounds_leaves_only():
    # round 2: kappa on the fresh cases, or the relabeled ones, on the round's leaves; the
    # relabeled cases' other leaves keep round-1 labels and mustn't count
    plan = {"leaves": [fx.CONSERVATIVE], "relabel": ["c0", "c1"], "fresh": ["c2", "c3"],
            "shared": ["c0", "c1", "c2", "c3"], "single": {}}  # fmt: skip
    labels = (_table(fx.CONSERVATIVE, ["MET", "NOT_MET", "MET", "NOT_MET"],
                     ["MET", "NOT_MET", "MET", "MET"])
              + _table(fx.RED, ["MET", "MET", "MET", "MET"], ["NOT_MET"] * 4))  # fmt: skip
    fresh, only = ag.plan_part(labels, plan, "fresh")
    assert {x.case_id for x in fresh} == {"c2", "c3"} and only == [fx.CONSERVATIVE]
    assert {x.criterion_id for x in fresh} == {fx.CONSERVATIVE}
    report = ag.kappa_report(fresh, fx.TREE, only=only)
    assert list(report) == [fx.CONSERVATIVE] and report[fx.CONSERVATIVE]["units"] == 2
    relabel, _ = ag.plan_part(labels, plan, "relabel")
    assert ag.kappa_report(relabel, fx.TREE, only=only)[fx.CONSERVATIVE]["mean_kappa"] == 1.0
    for bad in ("shared", "single", "leaves", "nowhere"):
        with pytest.raises(SystemExit, match="relabel or fresh"):
            ag.plan_part(labels, plan, bad)


def test_a_part_labeled_in_full_is_scored_on_every_leaf_and_an_empty_part_is_refused():
    # round 2b's fresh cases are labeled in full, so their kappa covers every leaf
    plan = {"round": "2b", "leaves": [fx.CONSERVATIVE], "fresh": ["c0", "c1"], "relabel": [],
            "full": ["c0", "c1"]}  # fmt: skip
    labels = _table(fx.CONSERVATIVE, ["MET", "NOT_MET"], ["MET", "NOT_MET"]) + _table(
        fx.RED, ["MET", "NOT_MET"], ["MET", "MET"]
    )
    fresh, only = ag.plan_part(labels, plan, "fresh")
    assert only is None and len(fresh) == len(labels)
    with pytest.raises(SystemExit, match="has no relabel cases"):
        ag.plan_part(labels, plan, "relabel")
