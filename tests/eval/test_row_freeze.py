"""The row freeze record: rows freeze one at a time; round 2b opens only once all have."""

from datetime import date

import pytest

from policylens.eval import row_freeze as rf

DAY = date(2026, 11, 9)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(rf, "REPO_ROOT", tmp_path)
    (tmp_path / "rules.json").write_text('{"a": 1}\n', encoding="utf-8")
    (tmp_path / "prompt.txt").write_text("judge these pairs\n", encoding="utf-8")
    return tmp_path


def test_a_row_freezes_with_its_files_hashes_and_the_record_is_incomplete_until_all_do(repo):
    record = repo / "evals" / "row_freeze.json"
    rf.add("F3/b0", "track-a", [repo / "rules.json"], path=record, today=DAY)
    entry = rf.load(record)["rows"]["F3/b0"]
    assert entry["owner"] == "track-a" and entry["frozen_on"] == "2026-11-09"
    assert list(entry["files"]) == ["rules.json"] and len(entry["files"]["rules.json"]) == 64
    assert rf.check(record, repo) == []
    assert not rf.complete(record, repo) and "F2/deep" in rf.missing(record)
    for row, owner in rf.ROWS.items():
        rf.add(row, owner, [repo / "prompt.txt"], path=record, today=DAY)
    assert rf.missing(record) == [] and rf.complete(record, repo)


def test_a_frozen_file_that_changes_reopens_nothing_and_is_reported(repo):
    record = repo / "row_freeze.json"
    for row, owner in rf.ROWS.items():
        rf.add(row, owner, [repo / "rules.json"], path=record, today=DAY)
    (repo / "rules.json").write_text('{"a": 2}\n', encoding="utf-8")
    [problem] = {p.split(":")[1].strip() for p in rf.check(record, repo)}
    assert problem.startswith("frozen file rules.json changed since 2026-11-09")
    assert not rf.complete(record, repo)
    (repo / "rules.json").unlink()
    assert all("is gone" in p for p in rf.check(record, repo))


def test_only_a_card_row_frozen_by_its_own_track_is_recorded(repo):
    record = repo / "row_freeze.json"
    with pytest.raises(ValueError, match="unknown row"):
        rf.add("F2/ensemble", "track-c", [repo / "rules.json"], path=record)
    with pytest.raises(ValueError, match="track-c's row"):
        rf.add("F2/deep", "track-b", [repo / "rules.json"], path=record)
    with pytest.raises(ValueError, match="at least one file"):
        rf.add("F2/deep", "track-c", [], path=record)
    assert not record.exists()


def test_a_file_outside_the_repository_or_in_the_holdout_is_refused(repo, tmp_path_factory):
    outside = tmp_path_factory.mktemp("elsewhere") / "x.txt"
    outside.write_text("x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inside the repository"):
        rf.add("F2/deep", "track-c", [outside], path=repo / "r.json")
    held = repo / "data" / "cases" / "holdout" / "x.jsonl"
    held.parent.mkdir(parents=True)
    held.write_text("{}\n", encoding="utf-8")
    with pytest.raises(PermissionError):
        rf.add("F2/deep", "track-c", [held], path=repo / "r.json")


def test_the_committed_record_if_any_has_no_changed_frozen_file():
    # CI: once rows freeze, a frozen file can't change without someone re-freezing it.
    assert rf.check() == []


def test_every_card_row_has_one_of_the_three_tracks():
    assert set(rf.ROWS.values()) == {"track-a", "track-b", "track-c"}
    assert {row.split("/")[0] for row in rf.ROWS} == {"F1", "F2", "F3"}
