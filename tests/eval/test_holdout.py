"""The guarded holdout loader (C9.4): every wall refuses before a file opens, every open is
logged, and read #1 writes no outcome.

Everything here runs on a throwaway git repo in tmp_path with fixture cases. No test opens,
names or hashes the real holdout.
"""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from policylens.eval import holdout, runner
from tests.eval.test_runner import PerCase
from tests.fixtures import pipeline as fx

NOW = datetime(2026, 11, 9, 20, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[2]
OK = {"POLICYLENS_HOLDOUT_READ": "read-1"}
FINAL = "# Holdout read #1: pre-registration\n\n- **Status:** Merged Nov 8, all three approving.\n"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   cwd=repo, check=True, capture_output=True)  # fmt: skip


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A committed repo with fixture cases as the holdout, its labels, and a freeze record."""
    repo = tmp_path / "repo"
    (repo / "cases").mkdir(parents=True)
    (repo / "labels").mkdir()
    (repo / "prereg").mkdir()
    rows = [c.model_copy(update={"split": "holdout"}) for c in fx.cases()]
    files = {
        "cases": repo / "cases" / "frozen_cases.jsonl",
        "gold": repo / "labels" / "gold_frozen.jsonl",
    }
    files["cases"].write_text("".join(c.model_dump_json() + "\n" for c in rows),
                              encoding="utf-8", newline="\n")  # fmt: skip
    files["gold"].write_text("".join(g.model_dump_json() + "\n" for g in fx.gold()),
                             encoding="utf-8", newline="\n")  # fmt: skip
    record = {f"{p.parent.name}/{p.name}": hashlib.sha256(p.read_bytes()).hexdigest()
              for p in files.values()}  # fmt: skip
    files["hashes"] = repo / "hashes.json"
    files["hashes"].write_text(json.dumps({"files": record}), encoding="utf-8", newline="\n")
    (repo / "prereg" / "read-1.md").write_text(FINAL, encoding="utf-8", newline="\n")
    (repo / ".gitignore").write_text("read.log\n", encoding="utf-8", newline="\n")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "fixture")
    monkeypatch.setattr(holdout, "REPO_ROOT", repo)
    return files


def open_read(repo_files, environ=OK, **kwargs):
    root = repo_files["hashes"].parent
    return holdout.HoldoutRead(
        "read-1", environ=environ, log=root / "read.log", hashes=repo_files["hashes"],
        preregistration_dir=root / "prereg", now=lambda: NOW, **kwargs,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("environ", "says"),
    [
        ({}, "set POLICYLENS_HOLDOUT_READ=read-1"),
        ({"POLICYLENS_HOLDOUT_READ": "read-2"}, "set POLICYLENS_HOLDOUT_READ=read-1"),
        (OK | {"CLAUDECODE": "1"}, "refused inside Claude Code"),
    ],
)
def test_a_read_must_be_named_by_the_person_outside_claude_code(repo, environ, says):
    with pytest.raises(holdout.HoldoutRefused, match=says):
        open_read(repo, environ)
    assert not (repo["hashes"].parent / "read.log").exists()


def test_an_unscheduled_read_and_a_draft_or_missing_preregistration_are_refused(repo, tmp_path):
    with pytest.raises(holdout.HoldoutRefused, match="isn't a scheduled read"):
        holdout.authorize("read-3", environ=OK)
    draft = tmp_path / "draft"
    draft.mkdir()
    with pytest.raises(holdout.HoldoutRefused, match="isn't pre-registered"):
        holdout.authorize("read-1", environ=OK, preregistration_dir=draft)
    (draft / "read-1.md").write_text("# x\n\n- **Status:** Draft. To fill.\n", encoding="utf-8")
    with pytest.raises(holdout.HoldoutRefused, match="still a draft"):
        holdout.authorize("read-1", environ=OK, preregistration_dir=draft)


def test_a_dirty_tree_is_refused_because_the_log_names_the_commit(repo):
    (repo["hashes"].parent / "stray.txt").write_text("x", encoding="utf-8")
    with pytest.raises(holdout.HoldoutRefused, match="commit or stash"):
        open_read(repo)


def test_each_open_is_checked_against_the_freeze_record_and_logged(repo):
    hr = open_read(repo)
    cases = hr.cases(repo["cases"])
    assert len(cases) == len(fx.cases()) and {c.split for c in cases} == {"holdout"}
    [line] = (repo["hashes"].parent / "read.log").read_text(encoding="utf-8").splitlines()
    entry = json.loads(line)
    assert entry["file"] == "cases/frozen_cases.jsonl" and entry["read"] == "read-1"
    assert entry["sha256"] == hashlib.sha256(repo["cases"].read_bytes()).hexdigest()
    assert len(entry["git_sha"]) == 40 and entry["at"] == NOW.isoformat()


def test_a_file_outside_the_record_or_changed_since_the_freeze_is_never_read(repo):
    hr = open_read(repo)
    other = repo["hashes"].parent / "prereg" / "read-1.md"
    with pytest.raises(holdout.HoldoutRefused, match="isn't in the holdout freeze record"):
        hr.open_text(other)
    with repo["cases"].open("a", encoding="utf-8") as f:
        f.write("\n")
    with pytest.raises(holdout.HoldoutRefused, match="isn't the frozen file"):
        hr.open_text(repo["cases"])
    assert not (repo["hashes"].parent / "read.log").exists()


def test_read_1_writes_retrieval_and_citation_metrics_and_no_outcome(repo, tmp_path):
    from tests.test_pipeline import GoldNLI, pipeline

    files = fx.write(tmp_path / "fixtures")
    hr = open_read(repo)
    hr.cases = lambda path=None: holdout.HoldoutRead.cases(hr, repo["cases"])
    hr.labels = lambda labels=None: holdout.HoldoutRead.labels(hr, {"gold": repo["gold"]})
    flags = files["tree"].with_name("red_flags.json")
    flags.write_text(json.dumps({"tree_version": "v0", "red_flags": list(fx.RED_FLAGS)}),
                     encoding="utf-8")  # fmt: skip
    out = holdout.run(hr, tree=files["tree"], red_flags_file=flags, out_root=tmp_path / "res",
                      pipeline=pipeline(PerCase(), tmp_path / "e", GoldNLI()), now=NOW)  # fmt: skip
    assert out.name == "2026-11-09-read-1"
    assert {p.name for p in out.iterdir()} == {"config.json", "metrics.json", "citations.jsonl"}
    gold = json.loads((out / "metrics.json").read_text(encoding="utf-8"))["pools"]["gold"]
    assert set(gold) == {"cases", "evidence_recall", "span_validity", "support_precision",
                         "refuting_citation_precision", "retrieval_recall"}  # fmt: skip
    assert gold["evidence_recall"]["overall"]["point"] == 1.0
    assert gold["span_validity"]["point"] == 1.0
    text = (out / "citations.jsonl").read_text(encoding="utf-8")
    assert "outcome" not in text and "status" not in text and "AUTO_APPROVE" not in text
    config = json.loads((out / "config.json").read_text(encoding="utf-8"))
    assert config["git_sha"] == hr.commit and config["cases"] == {"gold": len(fx.cases())}
    with pytest.raises(FileExistsError):
        holdout.run(hr, tree=files["tree"], red_flags_file=flags, out_root=tmp_path / "res",
                    pipeline=pipeline(PerCase(), tmp_path / "e", GoldNLI()), now=NOW)  # fmt: skip


def test_the_loader_takes_its_paths_from_config_and_the_runner_still_refuses_them():
    from policylens import config

    assert holdout.LABELS == {"gold": config.GOLD_HOLDOUT, "silver": config.SILVER_HOLDOUT}
    assert holdout.CASES.parent == config.CASES_HOLDOUT_DIR
    for path in (holdout.CASES, *holdout.LABELS.values()):
        with pytest.raises(PermissionError):
            runner.refuse_holdout(path)


def test_the_script_refuses_inside_claude_code(monkeypatch, capsys):
    import importlib.util

    spec = importlib.util.spec_from_file_location("holdout_read", ROOT / "scripts/holdout_read.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("POLICYLENS_HOLDOUT_READ", "read-1")
    assert script.main(["read-1"]) == 2
    assert "refused inside Claude Code" in capsys.readouterr().err
