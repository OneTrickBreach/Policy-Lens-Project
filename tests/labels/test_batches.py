"""Labeling batches (B7.3): plan order, dealing, refusals, progress, and sealing and collecting
labels, on synthetic inputs."""

import csv
import io
from datetime import date

import pytest

from policylens.data.splits import Assignment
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
