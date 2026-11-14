"""The recorded re-freeze of the holdout silver (B9.2): on temporary files only, never the
real holdout (D-008)."""

import json
from datetime import date

import pytest

from policylens import config
from policylens.data import cases as case_io

ON = date(2026, 11, 20)


@pytest.fixture
def frozen(tmp_path):
    """A frozen holdout in tmp_path: five files, the freeze record and an accepted D-053."""
    hold, gold_dir = tmp_path / "hold", tmp_path / "gold"
    hold.mkdir()
    gold_dir.mkdir()
    silver, gold = gold_dir / "silver_holdout.jsonl", gold_dir / "holdout.jsonl"
    files = [*case_io.holdout_files(hold, silver, gold), gold]
    for p in files:
        p.write_text(f'{{"file": "{p.name}"}}\n')
    out = tmp_path / "hashes.json"
    out.write_text(json.dumps({"files": case_io.hash_files(files, tmp_path),
                               "frozen_on": "2026-11-07"}))  # fmt: skip
    decisions = tmp_path / "decisions"
    decisions.mkdir()
    (decisions / "D-053-refreeze.md").write_text("# D-053\n\n- **Status:** Accepted (Nov 20)\n")
    allowed = (silver, hold / "manifests.jsonl")
    return {"root": tmp_path, "files": files, "out": out, "decisions": decisions,
            "allowed": allowed, "silver": silver, "hold": hold}  # fmt: skip


def _run(f, decision="D-053", on=ON):
    return case_io.refreeze_holdout(f["files"], decision, on, f["out"], f["root"],
                                    allowed=f["allowed"], decisions=f["decisions"])  # fmt: skip


def _regenerate(f):
    f["silver"].write_text('{"file": "silver, fixed rules"}\n')
    (f["hold"] / "manifests.jsonl").write_text('{"file": "manifests, fixed rules"}\n')


def test_a_refreeze_records_the_new_hashes_with_the_decision_and_date(frozen):
    f = frozen
    before = json.loads(f["out"].read_text())
    _regenerate(f)
    entry = _run(f)
    after = json.loads(f["out"].read_text())
    changed = ["gold/silver_holdout.jsonl", "hold/manifests.jsonl"]
    assert entry["decision"] == "D-053" and entry["on"] == "2026-11-20"
    assert sorted(entry["files"]) == changed
    for p in changed:
        assert entry["files"][p]["old"] == before["files"][p]
        assert entry["files"][p]["new"] == after["files"][p] != before["files"][p]
    # the cases, generation records and gold labels keep their frozen hashes
    for p in ("hold/holdout.jsonl", "hold/generation.jsonl", "gold/holdout.jsonl"):
        assert after["files"][p] == before["files"][p]
    assert after["frozen_on"] == "2026-11-07" and after["refrozen"] == [entry]
    # the record still checks out for hash-holdout, and keeps its history
    case_io.write_holdout_hashes(f["files"], f["out"], f["root"],
                                 gold=f["root"] / "gold" / "holdout.jsonl")  # fmt: skip
    assert json.loads(f["out"].read_text())["refrozen"] == [entry]


def test_a_second_refreeze_needs_its_own_record_and_keeps_the_first(frozen):
    f = frozen
    _regenerate(f)
    first = _run(f)
    f["silver"].write_text('{"file": "silver, later fix"}\n')
    with pytest.raises(SystemExit, match="re-froze the holdout already"):
        _run(f)
    (f["decisions"] / "D-060-later.md").write_text("- **Status:** Accepted\n")
    second = _run(f, "D-060")
    assert sorted(second["files"]) == ["gold/silver_holdout.jsonl"]
    assert json.loads(f["out"].read_text())["refrozen"] == [first, second]


@pytest.mark.parametrize("name", ["holdout.jsonl", "generation.jsonl"])
def test_a_changed_case_or_generation_file_refuses_and_writes_nothing(frozen, name):
    f = frozen
    _regenerate(f)
    (f["hold"] / name).write_text('{"file": "changed"}\n')
    before = f["out"].read_text()
    with pytest.raises(SystemExit, match=f"hold/{name}.*no longer match"):
        _run(f)
    assert f["out"].read_text() == before


def test_changed_gold_labels_refuse(frozen):
    f = frozen
    _regenerate(f)
    (f["root"] / "gold" / "holdout.jsonl").write_text('{"file": "relabeled"}\n')
    with pytest.raises(SystemExit, match="gold/holdout.jsonl.*no longer match"):
        _run(f)


@pytest.mark.parametrize(
    ("decision", "doc", "match"),
    [
        ("53", None, "isn't a decision record number"),
        ("D-053; rm", None, "isn't a decision record number"),
        ("D-054", None, "no decision record D-054"),
        ("D-053", "- **Status:** Proposed\n", "isn't Accepted"),
    ],
)
def test_the_decision_record_must_exist_and_be_accepted(frozen, decision, doc, match):
    f = frozen
    if doc:
        (f["decisions"] / "D-053-refreeze.md").write_text(doc)
    _regenerate(f)
    before = f["out"].read_text()
    with pytest.raises(SystemExit, match=match):
        _run(f, decision)
    assert f["out"].read_text() == before


def test_it_refuses_before_the_freeze_with_nothing_regenerated_or_with_files_added(frozen):
    f = frozen
    with pytest.raises(SystemExit, match="nothing to re-freeze"):
        _run(f)
    record = json.loads(f["out"].read_text())
    f["out"].write_text(json.dumps({"files": record["files"]}))  # no frozen_on
    _regenerate(f)
    with pytest.raises(SystemExit, match="isn't frozen yet"):
        _run(f)
    f["out"].write_text(json.dumps(record))
    extra = f["root"] / "hold" / "extra.jsonl"
    extra.write_text("{}\n")
    with pytest.raises(SystemExit, match="aren't in the freeze record"):
        case_io.refreeze_holdout([*f["files"], extra], "D-053", ON, f["out"], f["root"],
                                 allowed=f["allowed"], decisions=f["decisions"])  # fmt: skip
    with pytest.raises(SystemExit, match="weren't hashed"):
        case_io.refreeze_holdout(f["files"][:-1], "D-053", ON, f["out"], f["root"],
                                 allowed=f["allowed"], decisions=f["decisions"])  # fmt: skip


def test_only_the_holdout_silver_and_manifests_may_change_by_default():
    # the real paths come from config, never retyped (D-008); nothing here opens them
    assert case_io.REFREEZABLE == (config.SILVER_HOLDOUT,
                                   config.CASES_HOLDOUT_DIR / "manifests.jsonl")  # fmt: skip
    assert case_io.holdout_path() not in case_io.REFREEZABLE
    assert config.GOLD_HOLDOUT not in case_io.REFREEZABLE


@pytest.mark.parametrize(
    "argv",
    [
        ["cases", "refreeze-holdout", "--decision", "D-053"],
        ["cases", "refreeze-holdout"],
    ],
)
def test_refreezing_refuses_inside_claude_code(monkeypatch, argv):
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit, match="own terminal"):
        case_io.main()


@pytest.mark.parametrize(
    "argv",
    [["cases", "refreeze-holdout"], ["cases", "freeze-holdout", "--decision", "D-053"]],
)
def test_the_decision_goes_with_refreeze_and_only_with_it(monkeypatch, argv):
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.setattr("sys.argv", argv)
    monkeypatch.setattr(case_io, "holdout_files", lambda: pytest.fail("opened the holdout"))
    with pytest.raises(SystemExit, match="goes with refreeze-holdout"):
        case_io.main()
