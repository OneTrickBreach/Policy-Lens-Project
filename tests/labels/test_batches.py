"""Labeling batches (B7.3): plan order, dealing, refusals, progress, and sealing and collecting
labels, on synthetic inputs."""

import csv
import io
import json
from datetime import date

import pytest

from policylens.data.splits import Assignment
from policylens.eval import row_freeze
from policylens.labels import batches as b
from policylens.labels import sheets
from policylens.schemas import GoldLabel, PARequest
from tests.fixtures import pipeline as fx

HANDLES = ("ta", "tb", "tc")


def _world(n_val=40, n_dev=40, spare_for=None):
    """Assignments and gold cases; slot orders are deliberately not in case-ID order."""
    assignments, cases = [], []
    template = fx.cases()[0]
    for part, n in (("validation", n_val), ("dev-test", n_dev)):
        for i in range(n):
            cid = f"lbp-{part[:3]}{(n - i):06d}"  # IDs sort opposite to slot order
            assignments.append(Assignment(patient_id=f"p-{cid}", case_id=cid, branch="",
                                          partition=part, pool="gold", order=i))  # fmt: skip
            cases.append(template.model_copy(update={"case_id": cid, "pool": "gold"}))
    records = [{"case_id": c.case_id} for c in cases]
    if spare_for:  # a spare replaced this slot: the case on disk is the spare
        sid = "lbp-spare00001"
        assignments.append(Assignment(patient_id="p-s", case_id=sid, branch="",
                                      partition="validation", pool="spare", order=99))  # fmt: skip
        cases = [c for c in cases if c.case_id != spare_for]
        cases.append(template.model_copy(update={"case_id": sid, "pool": "gold"}))
        records = [r for r in records if r["case_id"] != spare_for]
        records.append({"case_id": sid, "replaces": spare_for})
    return assignments, records, cases


def test_shared_are_the_first_30_validation_slots_and_singles_are_dealt_evenly():
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES)
    by_order = [x.case_id for x in sorted(a, key=lambda x: (x.partition != "validation",
                                                             x.order))]  # fmt: skip
    assert plan["shared"] == by_order[:30]
    singles = [x for h in HANDLES for x in plan["single"][h]]
    assert sorted(singles) == sorted(by_order[30:60])
    assert [len(plan["single"][h]) for h in HANDLES] == [10, 10, 10]
    assert sum(x.startswith("lbp-val") for x in singles) == 10  # validation's last 10 first


def test_an_unblinded_annotator_gets_dev_test_singles_only():
    # D-033: the validation singles go to the blind annotators, the unblinded one takes
    # dev-test cases, and everyone still has 10
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES, unblinded=["tc"])
    assert plan["unblinded"] == ["tc"] and plan["unblinded_why"] == "D-033"
    assert [len(plan["single"][h]) for h in HANDLES] == [10, 10, 10]
    assert not any(x.startswith("lbp-val") for x in plan["single"]["tc"])
    assert [sum(x.startswith("lbp-val") for x in plan["single"][h]) for h in ("ta", "tb")] == [
        5, 5]  # fmt: skip
    plain = b.make_plan(b.gold_order(a, r, c), HANDLES)
    assert sorted(x for h in HANDLES for x in plan["single"][h]) == sorted(
        x for h in HANDLES for x in plain["single"][h]
    )  # the same 30, dealt differently
    assert plan["shared"] == plain["shared"]


def test_unblinded_handles_must_be_annotators_and_fit():
    a, r, c = _world()
    with pytest.raises(b.BatchError, match="must be annotators"):
        b.make_plan(b.gold_order(a, r, c), HANDLES, unblinded=["zz"])
    with pytest.raises(b.BatchError, match="don't fit"):
        b.make_plan(b.gold_order(a, r, c), HANDLES, unblinded=["ta", "tb", "tc"])


def test_a_spare_stands_in_its_slots_place():
    a0, _, _ = _world()
    slot = next(x.case_id for x in a0 if x.partition == "validation" and x.order == 2)
    a, r, c = _world(spare_for=slot)
    order = [cid for _, cid in b.gold_order(a, r, c)]
    assert order[2] == "lbp-spare00001" and slot not in order


def test_too_few_cases_are_refused():
    a, r, c = _world(n_val=40, n_dev=10)
    with pytest.raises(b.BatchError, match="needs 60"):
        b.make_plan(b.gold_order(a, r, c), HANDLES)


def test_a_shared_set_reaching_into_dev_test_is_refused():
    a, r, c = _world(n_val=20, n_dev=50)
    with pytest.raises(b.BatchError, match="validation gold cases"):
        b.make_plan(b.gold_order(a, r, c), HANDLES)


@pytest.mark.parametrize("handles", [("ta", "tb"), ("ta", "ta", "tb"),
                                     ("ta", "tb", "Jane Doe"), ("ta", "tb", "x" * 13)])  # fmt: skip
def test_bad_handles_are_refused(handles):
    a, r, c = _world()
    with pytest.raises(b.BatchError, match="handle"):
        b.make_plan(b.gold_order(a, r, c), handles)


def test_an_existing_plan_is_not_overwritten(tmp_path):
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES)
    path = b.write_plan(plan, tmp_path / "p.json")
    with pytest.raises(b.BatchError, match="--replace"):
        b.write_plan(plan, path)
    b.write_plan(plan, path, replace=True)
    assert b"\r" not in path.read_bytes()


def test_a_gold_case_nobody_assigned_is_refused():
    a, r, c = _world()
    stray = c[0].model_copy(update={"case_id": "lbp-nowhere000"})
    with pytest.raises(b.BatchError, match="unassigned"):
        b.gold_order(a, r, c + [stray])


def _labels(handle, case_ids, leaves=(fx.RED, fx.CONSERVATIVE, fx.RADICULAR)):
    return [GoldLabel(case_id=c, criterion_id=leaf, status="NOT_DOCUMENTED", evidence=[],
                      annotator=handle, labeled_on=date(2026, 11, 1))
            for c in case_ids for leaf in leaves]  # fmt: skip


def test_status_counts_complete_cases_toward_60():
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES)
    labels = []
    for h in HANDLES:  # everyone finishes the first 5 shared
        labels += _labels(h, plan["shared"][:5])
    labels += _labels("ta", plan["shared"][5:7])  # only ta: not complete yet
    labels += _labels("tb", plan["single"]["tb"][:3])
    labels += _labels("tc", plan["single"]["tc"][:1], leaves=(fx.RED,))  # started, partial
    labels += _labels("silver:notes-v6", plan["single"]["tc"])  # never counts
    s = b.status(plan, labels, fx.TREE)
    assert s["shared_complete"] == 5 and s["single_complete"] == 3 and s["gold_cases"] == 8
    assert s["per_annotator"]["ta"] == {"assigned": 40, "started": 7, "complete": 7}
    assert s["per_annotator"]["tc"] == {"assigned": 40, "started": 6, "complete": 5}


def test_the_plan_holds_case_ids_and_handles_only():
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES)
    assert set(plan) == {"version", "rule", "annotators", "unblinded", "unblinded_why", "shared",
                         "single"}  # fmt: skip
    assert all(isinstance(x, str) and x.startswith("lbp-") for x in plan["shared"])
    assert isinstance(c[0], PARequest)


def test_one_annotator_exports_only_their_own_sheets(tmp_path, monkeypatch):
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES, unblinded=["tc"])
    path = b.write_plan(plan, tmp_path / "plan.json")
    tree = tmp_path / "tree.json"
    tree.write_text(fx.TREE.model_dump_json())
    monkeypatch.setattr(b, "PLAN", path)
    monkeypatch.setattr(b, "_dev_inputs", lambda: (r, c))
    out = tmp_path / "out"
    monkeypatch.setattr("sys.argv", ["batches", "export", "--tree", str(tree), "--out", str(out),
                                     "--annotator", "tb"])  # fmt: skip
    b.main()
    assert [p.name for p in out.iterdir()] == ["tb"]
    assert len(list((out / "tb").glob("*.csv"))) == len(b.assigned(plan, "tb"))
    monkeypatch.setattr("sys.argv", ["batches", "export", "--tree", str(tree), "--out", str(out),
                                     "--annotator", "zz"])  # fmt: skip
    with pytest.raises(SystemExit, match="not an annotator"):
        b.main()


# --- sealing and collecting: the shared cases stay independent ---------------------------------


def _fill(tmp_path, plan, cases, handle, cids=None):
    """Export the annotator's sheets and fill some of them (every leaf NOT_DOCUMENTED)."""
    d = tmp_path / "sheets" / handle
    sheets.export([c for c in cases if c.case_id in set(b.assigned(plan, handle))], fx.TREE, d)
    for cid in cids if cids is not None else b.assigned(plan, handle):
        p = d / f"{cid}.csv"
        rows = list(csv.DictReader(io.StringIO(p.read_text())))
        for r in rows:
            r["status"] = "NOT_DOCUMENTED"
        buf = io.StringIO()
        w = csv.DictWriter(buf, sheets.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        p.write_text(buf.getvalue())
    return d


def _sealed(tmp_path, plan, cases, handle, cids=None):
    d = _fill(tmp_path, plan, cases, handle, cids)
    return b.sealed_text(b.seal(plan, handle, d, cases, fx.TREE, date(2026, 11, 3)))


def test_seal_imports_started_sheets_only_and_gives_a_stable_hash(tmp_path):
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES)
    first = plan["shared"][:5]
    text = _sealed(tmp_path, plan, c, "ta", first)
    labels = [GoldLabel.model_validate_json(x) for x in text.splitlines()]
    assert {x.annotator for x in labels} == {"ta"} and {x.case_id for x in labels} == set(first)
    assert b.progress(plan, labels, fx.TREE, "ta") == (5, 0)
    again = b.sealed_text(b.seal(plan, "ta", tmp_path / "sheets" / "ta", c, fx.TREE,
                                 date(2026, 11, 3)))  # fmt: skip
    assert b.sha256(again) == b.sha256(text)


def test_seal_refuses_a_bad_sheet_and_an_unknown_handle(tmp_path):
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES)
    d = _fill(tmp_path, plan, c, "ta", plan["shared"][:1])
    p = d / f"{plan['shared'][0]}.csv"
    p.write_text(p.read_text().replace("NOT_DOCUMENTED", "MAYBE", 1))
    with pytest.raises(b.BatchError, match=f"{plan['shared'][0]}.csv"):
        b.seal(plan, "ta", d, c, fx.TREE, date(2026, 11, 3))
    with pytest.raises(b.BatchError, match="not an annotator"):
        b.seal(plan, "zz", d, c, fx.TREE, date(2026, 11, 3))


def test_collect_needs_all_three_complete_on_shared_with_their_posted_hashes(tmp_path):
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES)
    texts = {f"{h}.jsonl": _sealed(tmp_path, plan, c, h, plan["shared"]) for h in HANDLES}
    expect = {h: b.sha256(texts[f"{h}.jsonl"]) for h in HANDLES}
    labels = b.collect(plan, texts, fx.TREE, expect)
    assert len(labels) == 3 * 30 * len(fx.TREE.leaves())
    with pytest.raises(b.BatchError, match="isn't the one tb posted"):
        b.collect(plan, texts, fx.TREE, {**expect, "tb": "0" * 64})
    with pytest.raises(b.BatchError, match=r"no sealed file from \['tc'\]"):
        b.collect(plan, {k: v for k, v in texts.items() if k != "tc.jsonl"}, fx.TREE, expect)
    short = _sealed(tmp_path / "short", plan, c, "tc", plan["shared"][:29])
    with pytest.raises(b.BatchError, match="tc has 29 of 30 shared"):
        b.collect(plan, {**texts, "tc.jsonl": short}, fx.TREE, {**expect, "tc": b.sha256(short)})
    mixed = texts["ta.jsonl"] + texts["tb.jsonl"]
    with pytest.raises(b.BatchError, match="not one plan annotator"):
        b.collect(plan, {**texts, "ta.jsonl": mixed}, fx.TREE, expect)


def test_seal_reads_a_sheet_saved_with_a_byte_order_mark(tmp_path):
    a, r, c = _world()
    plan = b.make_plan(b.gold_order(a, r, c), HANDLES)
    d = _fill(tmp_path, plan, c, "ta", plan["shared"][:2])
    plain = b.sealed_text(b.seal(plan, "ta", d, c, fx.TREE, date(2026, 11, 3)))
    for cid in plan["shared"][:2]:
        p = d / f"{cid}.csv"
        p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
    assert b.sealed_text(b.seal(plan, "ta", d, c, fx.TREE, date(2026, 11, 3))) == plain


def test_the_batch_commands_refuse_an_unfrozen_tree(tmp_path, monkeypatch):
    a, r, c = _world()
    path = b.write_plan(b.make_plan(b.gold_order(a, r, c), HANDLES), tmp_path / "plan.json")
    tree = tmp_path / "tree.json"
    tree.write_text(fx.TREE.model_copy(update={"tree_version": "v9"}).model_dump_json())
    monkeypatch.setattr(b, "PLAN", path)
    for cmd in (["export"], ["seal", "--annotator", "ta"], ["status"]):
        monkeypatch.setattr("sys.argv", ["batches", *cmd, "--tree", str(tree)])
        with pytest.raises(SystemExit, match="isn't frozen"):
            b.main()


# --- round 2: 2a relabels validation now; 2b labels dev-test after the row freeze -------------

ROUND2 = (fx.CONSERVATIVE,)  # the fixture tree's stand-in for C2, C10 and C15
ALL = [lf.id for lf in fx.TREE.leaves()]


def _rounds(unblinded=("tc",)):
    a, r, c = _world()
    order = b.gold_order(a, r, c)
    base = b.make_plan(order, HANDLES, unblinded=list(unblinded))
    return (base, b.make_round2a(base, order, leaves=ROUND2),
            b.make_round2b(base, order, leaves=ROUND2), c)  # fmt: skip


def _part(c):
    return "validation" if c.startswith("lbp-val") else "dev-test"


def test_round2a_relabels_the_shared_and_the_validation_singles_only():
    base, r2a, _, _ = _rounds()
    assert r2a["round"] == "2a" and r2a["rubric"] == ["D-040", "D-044"]
    assert r2a["leaves"] == list(ROUND2)
    assert r2a["shared"] == r2a["relabel"] == base["shared"] and r2a["full"] == []
    assert r2a["single"] == {h: [x for x in base["single"][h] if _part(x) == "validation"]
                             for h in HANDLES}  # fmt: skip
    assert [len(r2a["single"][h]) for h in HANDLES] == [5, 5, 0]  # tc saw validation (D-033)
    assert "opens_after" not in r2a


def test_round2b_relabels_dev_test_singles_and_labels_the_unused_gold_in_full():
    base, r2a, r2b, _ = _rounds()
    used = set(base["shared"]) | {x for cs in base["single"].values() for x in cs}
    assert r2b["round"] == "2b" and r2b["opens_after"]
    assert len(r2b["full"]) == 20 and not set(r2b["full"]) & used
    assert r2b["full_partitions"] == ["dev-test"]  # round 1 used all 40 validation gold
    assert r2b["shared"] == r2b["fresh"] == r2b["full"][:15]  # all three label 15 in full
    rest = [x for h in HANDLES for x in r2b["single"][h] if x in r2b["full"]]
    assert sorted(rest) == sorted(r2b["full"][15:])
    for h in HANDLES:  # dev-test singles relabeled by their own annotator
        assert [x for x in r2b["single"][h] if x in used] == [
            x for x in base["single"][h] if _part(x) == "dev-test"]  # fmt: skip
    # between them, 2a and 2b relabel every round-1 unit once
    relabeled = set(r2a["shared"]) | {x for p in (r2a, r2b) for cs in p["single"].values()
                                      for x in cs if x in used}  # fmt: skip
    assert relabeled == used


def test_round2b_refuses_too_few_unused_cases():
    a, r, c = _world()
    order = b.gold_order(a, r, c)
    with pytest.raises(b.BatchError, match="shares 21"):
        b.make_round2b(b.make_plan(order, HANDLES), order, shared=21)


def test_each_round_has_its_paths_and_round1_keeps_its_own():
    base, r2a, r2b, _ = _rounds()
    assert b.round_dirs(base) == (b.EXPORT_DIR / "round1", b.SEALED_DIR, b.LABELS_DIR)
    assert b.round_dirs(r2a) == (b.EXPORT_DIR / "round2a", b.SEALED_DIR / "round2a",
                                 b.LABELS_DIR / "round2a")  # fmt: skip
    assert b.round_dirs(r2b)[1] == b.SEALED_DIR / "round2b"


def test_a_cases_leaves_are_the_rounds_unless_it_is_labeled_in_full():
    base, r2a, r2b, _ = _rounds()
    assert b.case_leaves(base, fx.TREE, base["shared"][0]) == ALL
    assert b.case_leaves(r2a, fx.TREE, r2a["shared"][0]) == list(ROUND2)
    assert b.case_leaves(r2b, fx.TREE, r2b["full"][0]) == ALL
    dt_single = next(x for x in r2b["single"]["ta"] if x not in r2b["full"])
    assert b.case_leaves(r2b, fx.TREE, dt_single) == list(ROUND2)
    with pytest.raises(b.BatchError, match="aren't in tree"):
        b.case_leaves({**r2a, "leaves": ["C99.nothing"]}, fx.TREE, r2a["shared"][0])


def _freeze(path, rows=None, files=None):
    """A row freeze record with `rows` (default: every card row) frozen."""
    rows = row_freeze.ROWS if rows is None else rows
    path.write_text(json.dumps({"rows": {r: {"owner": row_freeze.ROWS[r], "frozen_on": "2026-11-09",
                                             "files": files or {}} for r in rows}}))  # fmt: skip
    return path


def test_2a_opens_once_d040_is_merged_and_2b_only_after_the_row_freeze(tmp_path):
    _, r2a, r2b, _ = _rounds()
    with pytest.raises(b.BatchError, match="D-040 isn't merged"):
        b.require_open(r2a, tmp_path)
    (tmp_path / "D-040-round-1-steward-calls.md").write_text("# D-040\n")
    with pytest.raises(b.BatchError, match="D-044 isn't merged"):  # every ruling, not just one
        b.require_open(r2a, tmp_path)
    (tmp_path / "D-044-c10-red-flag-cause.md").write_text("# D-044\n")
    b.require_open(r2a, tmp_path)
    b.require_open({"rubric": "D-040"}, tmp_path)  # a plan naming one decision
    b.require_open({"shared": []}, tmp_path / "nowhere")  # round 1 names no rubric
    freeze = tmp_path / "freeze.json"
    with pytest.raises(b.BatchError, match="isn't complete: not frozen: F1/classical"):
        b.require_open(r2b, tmp_path, freeze)  # no row frozen yet
    with pytest.raises(b.BatchError, match=r"not frozen: F3/policylens$"):
        b.require_open(
            r2b, tmp_path, _freeze(freeze, sorted(set(row_freeze.ROWS) - {"F3/policylens"}))
        )
    with pytest.raises(
        b.BatchError, match="changed since 2026-11-09"
    ):  # a row moved after it froze
        b.require_open(r2b, tmp_path, _freeze(freeze, files={"PLAN.md": "0" * 64}))
    _freeze(freeze)
    b.require_open(r2b, tmp_path, freeze)  # all 11 rows in, nothing changed


def _fill_round(tmp_path, plan, cases, handle, cids=None):
    d = tmp_path / f"r{plan['round']}" / handle
    for cid in b.assigned(plan, handle):
        sheets.export([x for x in cases if x.case_id == cid], fx.TREE, d,
                      b.case_leaves(plan, fx.TREE, cid))  # fmt: skip
    for cid in cids if cids is not None else b.assigned(plan, handle):
        p = d / f"{cid}.csv"
        rows = list(csv.DictReader(io.StringIO(p.read_text())))
        assert [r["criterion_id"] for r in rows] == b.case_leaves(plan, fx.TREE, cid)
        for r in rows:
            r["status"] = "NOT_DOCUMENTED"
        buf = io.StringIO()
        w = csv.DictWriter(buf, sheets.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        p.write_text(buf.getvalue())
    return d


def _seal_round(tmp_path, plan, cases, h, cids=None):
    d = _fill_round(tmp_path, plan, cases, h, cids)
    return b.sealed_text(b.seal(plan, h, d, cases, fx.TREE, date(2026, 11, 4)))


def test_round2a_seal_and_collect_cover_its_leaves_on_the_shared_30(tmp_path):
    _, r2a, _, c = _rounds()
    texts = {f"{h}.jsonl": _seal_round(tmp_path, r2a, c, h) for h in HANDLES}
    expect = {h: b.sha256(texts[f"{h}.jsonl"]) for h in HANDLES}
    labels = b.collect(r2a, texts, fx.TREE, expect)
    assert len(labels) == (3 * 30 + 5 + 5) * len(ROUND2)
    assert {x.criterion_id for x in labels} == set(ROUND2)
    assert b.progress(r2a, labels, fx.TREE, "ta") == (30, 5)
    short = _seal_round(tmp_path / "s", r2a, c, "tc", r2a["shared"][:29])
    with pytest.raises(b.BatchError, match="tc has 29 of 30 shared"):
        b.collect(r2a, {**texts, "tc.jsonl": short}, fx.TREE, {**expect, "tc": b.sha256(short)})


def test_round2b_seals_full_cases_on_every_leaf_and_relabels_on_the_rounds(tmp_path):
    _, _, r2b, c = _rounds()
    texts = {f"{h}.jsonl": _seal_round(tmp_path, r2b, c, h) for h in HANDLES}
    expect = {h: b.sha256(texts[f"{h}.jsonl"]) for h in HANDLES}
    labels = b.collect(r2b, texts, fx.TREE, expect)
    full = [x for x in labels if x.case_id in r2b["full"]]
    assert len(full) == (3 * 15 + 5) * len(ALL)
    assert {x.criterion_id for x in labels if x.case_id not in r2b["full"]} == set(ROUND2)
    n_single = len(r2b["single"]["tc"])
    assert b.progress(r2b, labels, fx.TREE, "tc") == (15, n_single)


def test_a_sheet_with_a_leaf_outside_the_round_is_refused(tmp_path):
    _, r2a, _, c = _rounds()
    cid = r2a["shared"][0]
    d = _fill(tmp_path, r2a, c, "ta", [cid])  # a full round-1 style sheet
    with pytest.raises(b.BatchError, match="isn't labeled in this round"):
        b.seal(r2a, "ta", d, c, fx.TREE, date(2026, 11, 4))


def test_a_relabel_replaces_the_round1_label_and_keeps_the_other_leaves(tmp_path):
    _, r2a, _, _ = _rounds()
    dev = tmp_path / "dev.jsonl"
    cid = r2a["relabel"][0]
    sheets.merge(dev, _labels("ta", [cid]))  # round 1: every leaf, labeled Nov 1
    sheets.merge(dev, [x.model_copy(update={"status": "NOT_MET", "labeled_on": date(2026, 11, 4)})
                       for x in _labels("ta", [cid], leaves=ROUND2)])  # fmt: skip
    got = {x["criterion_id"]: x["status"] for x in map(json.loads, dev.read_text().splitlines())}
    assert got[fx.CONSERVATIVE] == "NOT_MET" and got[fx.RED] == "NOT_DOCUMENTED"
    assert len(got) == len(ALL)


def test_round2_export_writes_each_cases_leaves(tmp_path, monkeypatch):
    _, r2a, r2b, c = _rounds()
    _, r, _ = _world()
    plans = {"2a": b.write_plan(r2a, tmp_path / "p2a.json"),
             "2b": b.write_plan(r2b, tmp_path / "p2b.json")}  # fmt: skip
    monkeypatch.setattr(b, "ROUND_PLANS", plans)
    monkeypatch.setattr(b, "_dev_inputs", lambda: (r, c))
    monkeypatch.setattr(b, "DECISIONS_DIR", tmp_path)
    tree = tmp_path / "tree.json"
    tree.write_text(fx.TREE.model_dump_json())

    def run(rnd):
        argv = ["batches", "export", "--round", rnd, "--tree", str(tree), "--out",
                str(tmp_path / rnd), "--annotator", "tb"]  # fmt: skip
        monkeypatch.setattr("sys.argv", argv)
        b.main()

    with pytest.raises(SystemExit, match="D-040 isn't merged"):
        run("2a")
    (tmp_path / "D-040-x.md").write_text("# D-040\n")
    (tmp_path / "D-044-x.md").write_text("# D-044\n")
    run("2a")
    out = tmp_path / "2a" / "tb"
    assert len(list(out.glob("*.csv"))) == 30 + 5
    sheet = (out / f"{r2a['shared'][0]}.csv").read_text()
    assert [x["criterion_id"] for x in csv.DictReader(io.StringIO(sheet))] == list(ROUND2)
    # an absent record (no row frozen), not the real one: with 11/11 rows frozen, round 2b
    # opens there, and this refusal has to hold whatever the real record says
    monkeypatch.setattr(b, "ROW_FREEZE", tmp_path / "absent-row-freeze.json")
    with pytest.raises(SystemExit, match="row freeze"):
        run("2b")
    monkeypatch.setattr(b, "ROW_FREEZE", _freeze(tmp_path / "freeze.json"))
    run("2b")
    out = tmp_path / "2b" / "tb"
    full = (out / f"{r2b['full'][0]}.csv").read_text()
    assert [x["criterion_id"] for x in csv.DictReader(io.StringIO(full))] == ALL
