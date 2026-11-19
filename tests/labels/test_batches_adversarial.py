"""The adversarial copies' labeling round (B10.1, labels/batches.py): its plan, paths, gate and
blank export. Fixture cases in tmp_path, except one check that the committed plan is what
`plan-adversarial` writes from the committed side file (IDs only)."""

import json

import pytest

from policylens import config
from policylens.data import adversarial as adv
from policylens.data import pt_missing as ptm
from policylens.labels import batches as b
from tests.data.test_pt_missing import _rules, _source


def _side(n_gold=2, n_silver=2):
    rows = []
    for i in range(n_gold + n_silver):
        pool = "gold" if i < n_gold else "silver"
        for t in ("imaging-missing-v1", "question-missing-v1"):
            rows.append({"case_id": f"lbp-c{i}{t[0]}", "derived_from": f"lbp-s{i}",
                         "source_pool": pool, "transform": t})  # fmt: skip
    return rows


SPLIT = {"lbp-s0": "deva", "lbp-s1": "teja", "lbp-s2": "ishan", "lbp-s3": "deva"}


def test_the_plan_assigns_each_copy_once_by_source_prefilled_or_blank():
    plan = b.make_adversarial_plan(_side(), SPLIT, {"lbp-s0": {"teja"}})
    copies = [c for cs in plan["single"].values() for c in cs]
    assert sorted(copies) == sorted(r["case_id"] for r in _side()) and len(set(copies)) == 8
    assert plan["shared"] == [] and plan["round"] == b.ADVERSARIAL  # one labeler per copy
    assert plan["prefill"] == ["lbp-c0i", "lbp-c0q", "lbp-c1i", "lbp-c1q"]
    assert plan["blank"] == ["lbp-c2i", "lbp-c2q", "lbp-c3i", "lbp-c3q"]
    assert plan["single"]["deva"] == ["lbp-c0i", "lbp-c0q", "lbp-c3i", "lbp-c3q"]
    assert plan["prefill_opens_after"] == "round 2b collect"
    assert "no kappa" in plan["rule"]


@pytest.mark.parametrize("split, labeled_by, why", [
    ({**SPLIT, "lbp-s0": "teja"}, {"lbp-s0": {"teja"}}, "labeled the source"),
    ({k: v for k, v in SPLIT.items() if k != "lbp-s3"}, {}, "no labeler in the split"),
    ({**SPLIT, "lbp-s9": "deva"}, {}, "no copy of it"),
    ({**SPLIT, "lbp-s3": "someone"}, {}, "isn't an annotator"),
])  # fmt: skip
def test_the_plan_refuses_a_split_that_breaks_its_rule(split, labeled_by, why):
    with pytest.raises(b.BatchError, match=why):
        b.make_adversarial_plan(_side(), split, labeled_by)


def test_a_silver_source_may_go_to_anyone():
    # the rule binds gold sources only: a silver source has no gold labeler
    b.make_adversarial_plan(_side(), {**SPLIT, "lbp-s2": "teja"}, {"lbp-s2": {"teja"}})


def test_the_committed_plan_is_the_one_plan_adversarial_writes():
    side = [json.loads(x) for x in b.SIDE_FILE.read_text(encoding="utf-8").splitlines()]
    singles: dict[str, set[str]] = {}
    for path in (b.PLAN, b.ROUND_PLANS["2b"]):
        for h, cs in json.loads(path.read_text(encoding="utf-8"))["single"].items():
            for c in cs:
                singles.setdefault(c, set()).add(h)
    want = b.make_adversarial_plan(side, b.ADVERSARIAL_SPLIT, singles)
    got = json.loads(b.ROUND_PLANS[b.ADVERSARIAL].read_text(encoding="utf-8"))
    assert got == want
    counts = {h: (sum(c in got["blank"] for c in cs), sum(c in got["prefill"] for c in cs))
              for h, cs in got["single"].items()}  # fmt: skip
    assert counts == {"deva": (5, 9), "teja": (5, 9), "ishan": (6, 8)}


def test_the_rounds_paths_and_gold_file_are_its_own():
    plan = {"round": b.ADVERSARIAL}
    assert b.round_dirs(plan) == (b.EXPORT_DIR / "adversarial", b.SEALED_DIR / "adversarial",
                                  b.LABELS_DIR / "adversarial")  # fmt: skip
    assert b.gold_path(b.ADVERSARIAL) == config.GOLD_DIR / "adversarial_dev.jsonl"
    assert b.gold_path("2b") == b.gold_path("1") == config.GOLD_DEV


def test_round_cases_reads_the_copies_for_the_adversarial_round(monkeypatch, tmp_path):
    gc, res, f = _source()
    copy = adv.make_copy(gc.case, gc.record, res, f.requested_on, adv.T2)
    path = tmp_path / "adversarial.jsonl"
    path.write_text(copy.case.model_dump_json() + "\n", encoding="utf-8")
    monkeypatch.setattr(b.case_io, "dev_path", lambda p: path if p == "adversarial" else None)
    assert [c.case_id for c in b.round_cases({"round": b.ADVERSARIAL})] == [copy.case.case_id]


def test_collected_says_why_a_round_isnt_in_yet(tmp_path):
    gc, *_ = _source()
    tree, *_ = _rules()
    plan = {"round": "2b", "annotators": ["deva"], "shared": [], "single": {"deva": []}}
    gold = tmp_path / "dev.jsonl"
    gold.write_text("", encoding="utf-8")
    assert b.collected(plan, tree, tmp_path, gold) == [
        "deva's round-2b labels aren't committed (deva.jsonl)"]  # fmt: skip
    (tmp_path / "deva.jsonl").write_text("", encoding="utf-8")
    assert b.collected(plan, tree, tmp_path, gold) == []  # an empty batch, all merged


def test_export_writes_blank_sheets_now_and_holds_prefilled_ones(monkeypatch, tmp_path):
    gc, res, f = _source()
    tree, *_ = _rules()
    blank = adv.make_copy(gc.case, gc.record, res, f.requested_on, adv.T2)
    pre = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    plan = {"round": b.ADVERSARIAL, "annotators": ["deva"], "shared": [],
            "single": {"deva": [blank.case.case_id, pre.case.case_id]},
            "blank": [blank.case.case_id], "prefill": [pre.case.case_id]}  # fmt: skip
    monkeypatch.setattr(b, "round_cases", lambda p: [blank.case, pre.case])
    side = tmp_path / "side.jsonl"
    side.write_text("".join(json.dumps(c.source) + "\n" for c in (blank, pre)), encoding="utf-8")
    monkeypatch.setattr(b, "SIDE_FILE", side)
    monkeypatch.setattr(b, "collected", lambda *a, **k: ["round 2b isn't collected"])
    report = b.export_adversarial(plan, tree, tmp_path / "out", ["deva"])
    assert report["deva"]["blank"] == 1 and report["deva"]["prefill"] == 0
    assert report["deva"]["waiting"] == ["round 2b isn't collected"]
    written = sorted(p.name for p in (tmp_path / "out" / "deva").iterdir())
    assert written == [f"{blank.case.case_id}.csv", f"{blank.case.case_id}.md"]
    sheet = (tmp_path / "out" / "deva" / f"{blank.case.case_id}.csv").read_text()
    assert blank.source["transform"] not in sheet and gc.case.case_id not in sheet  # blind
