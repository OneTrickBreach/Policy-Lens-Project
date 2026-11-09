"""Holdout gold labeling (D-048): export and seal through the read-1 loader, on synthetic
holdout-shaped cases and tmp_path only. No real holdout file is ever touched."""

import csv
import io
import json
from datetime import date

import pytest

from policylens import config
from policylens.data import cases as case_io
from policylens.labels import batches, sheets
from policylens.labels import holdout_labels as hl
from tests.fixtures import pipeline as fx

DAY = date(2026, 11, 6)
REPO_TREE = config.CRITERIA_DIR / "criteria_tree.v1.json"


def _holdout(n=hl.GOLD_CASES, silver=3):
    base = fx.cases()[0]
    gold = [base.model_copy(update={"case_id": f"lbp-hg{i:08d}", "split": "holdout",
                                    "pool": "gold"}) for i in range(n)]  # fmt: skip
    rest = [base.model_copy(update={"case_id": f"lbp-hs{i:08d}", "split": "holdout",
                                    "pool": "silver"}) for i in range(silver)]  # fmt: skip
    return gold + rest


class FakeRead:
    """Stands in for eval/holdout.HoldoutRead: what it opens, and how often."""

    def __init__(self, cases):
        self._cases, self.opened = cases, 0

    def cases(self):
        self.opened += 1
        return list(self._cases)


def _fill(d, status="NOT_DOCUMENTED", skip=()):
    for p in sorted(d.glob("*.csv")):
        if p.stem in skip:
            continue
        rows = list(csv.DictReader(io.StringIO(p.read_text())))
        for r in rows:
            r["status"] = status
        buf = io.StringIO()
        w = csv.DictWriter(buf, sheets.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        p.write_text(buf.getvalue())


def test_export_writes_the_40_gold_cases_blank_and_never_overwrites(tmp_path):
    read = FakeRead(_holdout())
    assert hl.export(read, fx.TREE, "tc", tmp_path, today=DAY) == 40 and read.opened == 1
    d = tmp_path / "tc"
    assert len(list(d.glob("*.csv"))) == len(list(d.glob("*.md"))) == 40
    assert not list(d.glob("lbp-hs*"))  # silver holdout cases aren't labeled here
    rows = list(csv.DictReader(io.StringIO(next(d.glob("*.csv")).read_text())))
    assert {r["status"] for r in rows} == {""} and set(rows[0]) == set(sheets.COLUMNS)
    with pytest.raises(hl.HoldoutLabelError, match="already holds sheets"):
        hl.export(read, fx.TREE, "tc", tmp_path, today=DAY)


def test_export_and_seal_refuse_outside_the_window_or_without_40_gold_cases(tmp_path):
    with pytest.raises(hl.HoldoutLabelError, match="window ended"):
        hl.export(FakeRead(_holdout()), fx.TREE, "tc", tmp_path, today=date(2026, 11, 11))
    with pytest.raises(hl.HoldoutLabelError, match="39 gold holdout cases, not 40"):
        hl.export(FakeRead(_holdout(n=39)), fx.TREE, "tc", tmp_path, today=DAY)
    with pytest.raises(hl.HoldoutLabelError, match="window ended"):
        hl.seal(FakeRead(_holdout()), fx.TREE, "tc", tmp_path, date(2026, 11, 11), fx.RED_FLAGS)


def test_seal_needs_every_case_complete_and_writes_sorted_labels(tmp_path):
    read = FakeRead(_holdout())
    hl.export(read, fx.TREE, "tc", tmp_path, today=DAY)
    d = tmp_path / "tc"
    first = sorted(d.glob("*.csv"))[0].stem
    _fill(d, skip={first})
    with pytest.raises(hl.HoldoutLabelError, match="1 of 40 cases aren't complete"):
        hl.seal(read, fx.TREE, "tc", d, DAY, fx.RED_FLAGS)
    _fill(d)
    labels = hl.seal(read, fx.TREE, "tc", d, DAY, fx.RED_FLAGS)
    assert len(labels) == 40 * len(fx.TREE.leaves())
    assert {(x.annotator, x.labeled_on) for x in labels} == {("tc", DAY)}
    out = tmp_path / "gold" / "holdout.jsonl"
    digest = hl.write(labels, out)
    assert digest == batches.sha256(out.read_text()) and b"\r" not in out.read_bytes()
    (d / f"{first}.csv").unlink()
    with pytest.raises(hl.HoldoutLabelError, match=f"{first}.csv: no sheet"):
        hl.seal(read, fx.TREE, "tc", d, DAY, fx.RED_FLAGS)


def test_the_dev_sheet_import_still_refuses_holdout_cases(tmp_path):
    read = FakeRead(_holdout())
    hl.export(read, fx.TREE, "tc", tmp_path, today=DAY)
    _fill(tmp_path / "tc")
    p = sorted((tmp_path / "tc").glob("*.csv"))[0]
    with pytest.raises(sheets.SheetError, match="holdout case; never imported from here"):
        sheets.import_sheet(p.read_text(), _holdout(), fx.TREE, "tc", DAY)


@pytest.mark.parametrize("environ", [{"CLAUDECODE": "1", "POLICYLENS_HOLDOUT_READ": "read-1"},
                                     {}, {"POLICYLENS_HOLDOUT_READ": "read-2"}])  # fmt: skip
def test_the_command_is_refused_by_the_loader_before_any_holdout_file(environ, monkeypatch):
    # inside Claude Code, or without read 1 named twice, HoldoutRead refuses before it opens
    # anything; the tool never reaches the holdout another way
    monkeypatch.setattr(hl, "export", lambda *a, **k: pytest.fail("export ran"))
    with pytest.raises(SystemExit, match="refused"):
        hl.main(["export", "--annotator", "tc", "--tree", str(REPO_TREE)], environ=environ)


def test_export_and_seal_refuse_until_the_record_is_frozen(tmp_path, monkeypatch):
    record = tmp_path / "hashes.json"
    with pytest.raises(hl.HoldoutLabelError, match="isn't frozen yet"):
        hl._frozen(record)  # no record
    record.write_text(json.dumps({"files": {"a": "0" * 64}}))
    with pytest.raises(hl.HoldoutLabelError, match="isn't frozen yet"):
        hl._frozen(record)  # hashed, not frozen
    record.write_text(json.dumps({"files": {"a": "0" * 64}, "frozen_on": "2026-11-08"}))
    assert hl._frozen(record) == "2026-11-08"
    # Through the command: past the loader, both refuse before opening anything.
    from policylens.eval import holdout

    monkeypatch.setattr(holdout, "HoldoutRead", lambda *a, **k: FakeRead(_holdout()))
    monkeypatch.setattr(hl, "FREEZE_RECORD", tmp_path / "unfrozen.json")
    monkeypatch.setattr(hl, "export", lambda *a, **k: pytest.fail("export ran"))
    monkeypatch.setattr(hl, "seal", lambda *a, **k: pytest.fail("seal ran"))
    for cmd in ("export", "seal"):
        with pytest.raises(SystemExit, match="isn't frozen yet"):
            hl.main([cmd, "--annotator", "tc", "--tree", str(REPO_TREE)], environ={})


def test_the_tool_calls_no_model_and_names_holdout_paths_only_through_config():
    src = (config.REPO_ROOT / "policylens" / "labels" / "holdout_labels.py").read_text()
    for banned in ("policylens.llm", "openrouter", "verify.support", "retrieval", "extract"):
        assert banned not in src.lower(), banned
    assert "data/cases/holdout" not in src.replace("data/cases/holdout/labeling/<", "")
    assert hl.LABEL_DIR.is_relative_to(config.CASES_HOLDOUT_DIR)  # guarded and git-ignored


def test_hash_holdout_adds_the_gold_labels_once_they_exist(tmp_path):
    hold, silver, gold = tmp_path / "hold", tmp_path / "silver.jsonl", tmp_path / "gold.jsonl"
    names = [p.name for p in case_io.holdout_files(hold, silver, gold)]
    assert names == ["holdout.jsonl", "generation.jsonl", "manifests.jsonl", "silver.jsonl"]
    gold.write_text("{}\n")
    assert case_io.holdout_files(hold, silver, gold)[-1] == gold


def _frozen_tree(tmp_path):
    """Four synthetic holdout-shaped files, hashed, then frozen; and the record."""
    hold, silver, gold = tmp_path / "hold", tmp_path / "silver.jsonl", tmp_path / "gold.jsonl"
    hold.mkdir()
    for p in (hold / "holdout.jsonl", hold / "generation.jsonl", hold / "manifests.jsonl", silver):
        p.write_text(f"{p.name}\n")
    out = tmp_path / "hashes.json"

    def write(**kw):
        files = case_io.holdout_files(hold, silver, gold)
        return case_io.write_holdout_hashes(files, out, tmp_path, gold=gold, **kw)

    write()
    write(freeze_on=date(2026, 11, 8))
    return hold, silver, gold, out, write


def test_the_freeze_stamps_the_record_once_and_needs_every_file_unchanged(tmp_path):
    hold, _, _, out, write = _frozen_tree(tmp_path)
    record = json.loads(out.read_text())
    assert record["frozen_on"] == "2026-11-08" and len(record["files"]) == 4
    with pytest.raises(SystemExit, match="frozen on 2026-11-08 already"):
        write(freeze_on=date(2026, 11, 9))
    # A fresh record whose files changed since they were hashed can't be frozen.
    out.unlink()
    write()
    (hold / "manifests.jsonl").write_text("changed\n")
    with pytest.raises(SystemExit, match="no longer match"):
        write(freeze_on=date(2026, 11, 8))


def test_after_the_freeze_hash_holdout_only_adds_the_sealed_gold_labels(tmp_path):
    hold, silver, gold, out, write = _frozen_tree(tmp_path)
    before = json.loads(out.read_text())["files"]
    write()  # nothing new: the record is unchanged
    assert json.loads(out.read_text())["files"] == before
    gold.write_text("{}\n")
    hashes = write()
    record = json.loads(out.read_text())
    assert len(hashes) == 5 and record["frozen_on"] == "2026-11-08"
    assert {k: v for k, v in record["files"].items() if k in before} == before
    # Re-sealing different gold labels, or changing a frozen file, is refused.
    gold.write_text("{}\n{}\n")
    with pytest.raises(SystemExit, match="no longer match"):
        write()
    gold.write_text("{}\n")
    silver.write_text("regenerated\n")
    with pytest.raises(SystemExit, match="no longer match"):
        write()
    assert json.loads(out.read_text()) == record  # a refusal leaves the record as it was


def test_after_the_freeze_no_other_file_is_added(tmp_path):
    hold, silver, gold, out, write = _frozen_tree(tmp_path)
    extra = hold / "extra.jsonl"
    extra.write_text("x\n")
    files = [*case_io.holdout_files(hold, silver, gold), extra]
    with pytest.raises(SystemExit, match="only the sealed gold labels"):
        case_io.write_holdout_hashes(files, out, tmp_path, gold=gold)
