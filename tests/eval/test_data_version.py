"""The data version record on a throwaway git repo: written, checked, and never reading the
holdout's guarded paths (D-008)."""

import json
import subprocess
from pathlib import Path

import pytest

from policylens import config
from policylens.eval import data_version as dv


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    data = root / "data"
    (data / "cases" / "dev").mkdir(parents=True)
    (data / "policies").mkdir()
    (data / "gold").mkdir()
    (data / "cases" / "dev" / "validation.jsonl").write_text('{"case_id": "x"}\n', "utf-8")
    (data / "policies" / "manifest.json").write_text(json.dumps({"id": "LCD L34220"}), "utf-8")
    (data / "gold" / "holdout.jsonl").write_text("guarded\n", "utf-8")  # a guarded path
    git(root, "init", "-q")
    git(root, "-c", "user.email=t@t", "-c", "user.name=t", "add", ".")
    git(root, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "data")
    monkeypatch.setattr(config, "REPO_ROOT", root)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(dv, "VERSION_FILE", data / "data_version.json")
    monkeypatch.setattr(dv, "GUARDED", (data / "cases" / "holdout", data / "gold" / "holdout.jsonl",
                                        data / "gold" / "silver_holdout.jsonl"))  # fmt: skip
    real = dv.sha256

    def never_guarded(path):
        assert not dv.guarded(Path(path).resolve().relative_to(root.resolve()).as_posix())
        return real(path)

    monkeypatch.setattr(dv, "sha256", never_guarded)
    return root


def test_the_record_lists_every_committed_data_file_but_the_holdout(repo):
    record = dv.write()
    assert list(record["files"]) == ["data/cases/dev/validation.jsonl",
                                     "data/policies/manifest.json"]  # fmt: skip
    entry = record["files"]["data/cases/dev/validation.jsonl"]
    assert len(entry["sha256"]) == 64 and "Synthea" in entry["source"]
    assert record["external"]["policy"]["id"] == "LCD L34220"
    assert dv.problems() == []


def test_every_external_pin_has_its_date():
    ext = dv.external()
    assert ext["policy"]["retrieved_on"] and ext["synthea"]["retrieved_on"] == "2026-10-30"
    assert {m["retrieved_on"] for m in ext["local_models"].values()} == {"2026-10-28"}
    # OpenRouter roles are API model IDs, not downloads: pinned, not retrieved.
    assert ext["llm_models"]["pinned_on"] == "2026-11-02" and ext["llm_models"]["roles"]
    assert "retrieved_on" not in ext["llm_models"]


def test_a_role_change_moves_the_roles_pin_date():
    """The roles as pinned on LLM_ROLES_PINNED_ON. A changed role fails here until its pin date
    and this snapshot change with it, so the record never pairs new roles with an old date."""
    from policylens.llm import models

    assert dv.LLM_ROLES_PINNED_ON == "2026-11-02"
    assert dict(models.ROLES) == {
        "extraction": "nvidia/nemotron-3-super-120b-a12b",
        "extraction_fast": "nvidia/nemotron-3.5-lightning:free",
        "extraction_free_candidate": "nvidia/nemotron-3.5-super-vl:free",
        "generator": "google/gemma-4-31b-it",
        "judge": "thinkingmachines/inkling-small",
    }


def test_the_data_readme_has_a_source():
    assert dv._source("data/README.md") != "unlisted"


def test_every_committed_data_file_has_its_source():
    # A new data folder gets its line in SOURCES in the change that commits it (data/gap/, B10.2)
    files = dv.read()["files"]
    assert files and not sorted(rel for rel, f in files.items() if f["source"] == "unlisted")


def test_a_changed_added_or_removed_file_is_a_problem(repo):
    dv.write()
    (repo / "data" / "cases" / "dev" / "validation.jsonl").write_text("changed\n", "utf-8")
    (repo / "data" / "cases" / "dev" / "train.jsonl").write_text("new\n", "utf-8")
    git(repo, "add", "data/cases/dev/train.jsonl")
    git(repo, "rm", "-q", "data/policies/manifest.json", "--cached")
    found = dv.problems()
    assert any("validation.jsonl: its SHA-256 differs" in p for p in found)
    assert any("train.jsonl: committed but not in the record" in p for p in found)
    assert any("manifest.json: in the record but not committed" in p for p in found)


def test_a_missing_record_says_how_to_write_one(repo):
    assert "data_version.py write" in dv.problems()[0]


def test_guarded_paths_are_known_by_name():
    assert dv.guarded("data/cases/holdout/holdout.jsonl")
    assert dv.guarded("data/gold/holdout.jsonl") and dv.guarded("data/gold/silver_holdout.jsonl")
    assert not dv.guarded("data/splits/holdout_hashes.v1.json")
    assert not dv.guarded("data/cases/holdouts.jsonl")


# The committed record itself is checked by CI's "Data version" step, not by a test here, so a
# local test run in the middle of a data change doesn't fail before its `write`.
