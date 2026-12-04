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
    log = (repo["hashes"].parent / "read.log").read_text(encoding="utf-8").splitlines()
    assert {json.loads(x)["file"] for x in log} == {"cases/frozen_cases.jsonl",
                                                    "labels/gold_frozen.jsonl"}  # fmt: skip
    with pytest.raises(FileExistsError):
        holdout.run(hr, tree=files["tree"], red_flags_file=flags, out_root=tmp_path / "res",
                    pipeline=pipeline(PerCase(), tmp_path / "e", GoldNLI()), now=NOW)  # fmt: skip


# ---- Read 2 (C12.1): advisory reported, gate beside it, from one gated run ------------------

SILVER = ("fx-02-near-miss", "fx-04-red-flag", "fx-06-copy-forward")
NEAR_MISS = "Started physical therapy last week."


@pytest.fixture
def repo2(tmp_path, monkeypatch):
    """Read 2's repo: the fixture cases split between the pools, both pools' labels, the
    silver near-miss's manifest, a merged read-2 record, and a freeze record of all four."""
    from tests.eval.test_metrics_c91 import manifest

    repo = tmp_path / "repo"
    for folder in ("cases", "labels", "prereg"):
        (repo / folder).mkdir(parents=True)
    rows = [c.model_copy(update={"split": "holdout",
                                 "pool": "silver" if c.case_id in SILVER else "gold"})
            for c in fx.cases()]  # fmt: skip
    near = next(c for c in rows if c.case_id == "fx-02-near-miss")
    contents = {
        "cases": (repo / "cases" / "frozen_cases.jsonl", rows),
        "manifests": (repo / "cases" / "frozen_manifests.jsonl", [manifest(near, NEAR_MISS)]),
        "gold": (repo / "labels" / "gold_frozen.jsonl",
                 [g for g in fx.gold() if g.case_id not in SILVER]),
        "silver": (repo / "labels" / "silver_frozen.jsonl",
                   [g for g in fx.gold() if g.case_id in SILVER]),
    }  # fmt: skip
    files = {}
    for key, (path, items) in contents.items():
        path.write_text("".join(r.model_dump_json() + "\n" for r in items),
                        encoding="utf-8", newline="\n")  # fmt: skip
        files[key] = path
    record = {f"{p.parent.name}/{p.name}": hashlib.sha256(p.read_bytes()).hexdigest()
              for p in files.values()}  # fmt: skip
    files["hashes"] = repo / "hashes.json"
    files["hashes"].write_text(json.dumps({"files": record}), encoding="utf-8", newline="\n")
    final = FINAL.replace("#1", "#2").replace("Nov 8", "Dec 4")
    (repo / "prereg" / "read-2.md").write_text(final, encoding="utf-8", newline="\n")
    (repo / ".gitignore").write_text("read.log\n", encoding="utf-8", newline="\n")
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "fixture")
    monkeypatch.setattr(holdout, "REPO_ROOT", repo)
    return files


def freeze_record(tmp_path, fixtures, *, drop=None, b0=None):
    """A row freeze with every card row: F3/b0 freezes the fixture B0 rules (or `b0`), and
    each other row the fixture tree. `drop` leaves one row out."""
    from policylens.eval import row_freeze

    def entry(path):
        return {"owner": "x", "frozen_on": "2026-11-18",
                "files": {path.relative_to(tmp_path).as_posix():
                          hashlib.sha256(path.read_bytes()).hexdigest()}}  # fmt: skip

    rows = {row: entry(b0 or fixtures["b0_rules"]) if row == "F3/b0" else entry(fixtures["tree"])
            for row in row_freeze.ROWS if row != drop}  # fmt: skip
    for row, owner in row_freeze.ROWS.items():
        if row in rows:
            rows[row]["owner"] = owner
    record = tmp_path / "row_freeze.json"
    record.write_text(json.dumps({"rows": rows}), encoding="utf-8", newline="\n")
    return record


def read_2(files, tmp_path, stage2="gate", tamper=None):
    """Read 2 on the fixture repo. `tamper(fixtures, record)` runs after the row freeze is
    written and before the read, and returns the B0 rules the read is given."""
    from tests.test_pipeline import GoldNLI, pipeline

    root = files["hashes"].parent
    hr = holdout.HoldoutRead(
        "read-2", environ={"POLICYLENS_HOLDOUT_READ": "read-2"}, log=root / "read.log",
        hashes=files["hashes"], preregistration_dir=root / "prereg", now=lambda: NOW,
    )  # fmt: skip
    hr.cases = lambda path=None: holdout.HoldoutRead.cases(hr, files["cases"])
    hr.labels = lambda labels=None: holdout.HoldoutRead.labels(
        hr, {"gold": files["gold"], "silver": files["silver"]}
    )
    hr.manifests = lambda path=None: holdout.HoldoutRead.manifests(hr, files["manifests"])
    fixtures = fx.write(tmp_path / "fixtures")
    flags = fixtures["tree"].with_name("red_flags.json")
    flags.write_text(json.dumps({"tree_version": "v0", "red_flags": list(fx.RED_FLAGS)}),
                     encoding="utf-8")  # fmt: skip
    record = freeze_record(tmp_path, fixtures)
    b0_rules = tamper(fixtures, record) if tamper else fixtures["b0_rules"]
    gated = pipeline(PerCase(), tmp_path / "e", GoldNLI(), stage2=stage2)
    out = holdout.run(hr, tree=fixtures["tree"], red_flags_file=flags, out_root=tmp_path / "res",
                      pipeline=gated, client=PerCase(), b0_rules=b0_rules, now=NOW,
                      freeze=record, freeze_root=tmp_path)  # fmt: skip
    return hr, out, fixtures


def test_read_2_reports_advisory_with_gate_beside_it_from_one_gated_run(repo2, tmp_path):
    hr, out, fixtures = read_2(repo2, tmp_path)
    assert out.name == "2026-11-09-read-2"
    files = {"config.json", "metrics.json", "decisions.jsonl", "decisions-b0.jsonl",
             "decisions-b1.jsonl"}  # fmt: skip
    assert {p.name for p in out.iterdir()} == files
    result = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert list(result["systems"]) == ["pipeline", "b0", "b1"]
    ours = result["systems"]["pipeline"]
    assert list(ours["modes"]) == ["advisory", "gate"]
    adv, gate = ours["modes"]["advisory"], ours["modes"]["gate"]
    # Gate approves the approvable cases (perfect extraction); advisory escalates them.
    assert gate["gold"]["system_outcomes"] == {"AUTO_APPROVE": 2, "ESCALATE": 1,
                                               "INSUFFICIENT_DOCUMENTATION": 1}  # fmt: skip
    assert adv["gold"]["system_outcomes"] == {"ESCALATE": 3, "INSUFFICIENT_DOCUMENTATION": 1}
    assert gate["silver"]["system_outcomes"] == {"AUTO_APPROVE": 2, "ESCALATE": 1}
    assert adv["silver"]["system_outcomes"] == {"ESCALATE": 3}
    for pool in ("gold", "silver"):
        assert gate[pool]["coverage"]["successes"] == 2
        assert adv[pool]["coverage"]["successes"] == 0
        assert adv[pool]["false_approval_rate"]["n"] == 0
        # The citations, verdicts and statuses are the same run's, so every span metric is too.
        for key in ("evidence_recall", "span_validity", "support_precision",
                    "refuting_citation_precision", "retrieval_recall"):  # fmt: skip
            assert adv[pool][key] == gate[pool][key], (pool, key)
    # Silver's near-miss catch rate, from the frozen manifests; gold has no near-miss metric.
    assert gate["silver"]["near_misses_planted"] == 1 and adv["silver"]["near_misses_planted"] == 1
    assert "near_miss_catch_rate" in gate["silver"] and "near_miss_catch_rate" not in gate["gold"]
    calls = ours["extraction"]
    assert calls["calls"] == calls["cached"] + calls["made"] > 0
    assert ours["cost_and_latency"]["cases"] == len(fx.cases())
    # The decisions written are the gated run's; advisory is derived from them.
    written = [json.loads(x) for x in (out / "decisions.jsonl").read_text("utf-8").splitlines()]
    assert {d["provenance"]["prompt_versions"]["stage2_mode"] for d in written} == {"gate"}
    config = json.loads((out / "config.json").read_text(encoding="utf-8"))
    assert config["stage2_modes"] == {"reported": "advisory", "beside_it": "gate", "threshold": 0.0}
    # B0 and B1 on the same cases and labels, as frozen, each pool scored apart.
    for system in ("b0", "b1"):
        theirs = result["systems"][system]
        assert set(theirs["pools"]) == {"gold", "silver"}
        assert theirs["cost_and_latency"]["cases"] == len(fx.cases())
        assert ("extraction" in theirs) == (system == "b1")
        rows = (out / f"decisions-{system}.jsonl").read_text("utf-8").splitlines()
        assert len(rows) == len(fx.cases())
    b0_sha = hashlib.sha256(fixtures["b0_rules"].read_bytes()).hexdigest()
    assert list(config["baselines"]["b0"]["rules"].values()) == [b0_sha]
    assert "extraction" in config["baselines"]["b1"]["models"]
    # Every holdout file read 2 opens is logged once: the cases, both labels, the manifests.
    log = (repo2["hashes"].parent / "read.log").read_text(encoding="utf-8").splitlines()
    assert sorted(json.loads(x)["file"] for x in log) == [
        "cases/frozen_cases.jsonl", "cases/frozen_manifests.jsonl",
        "labels/gold_frozen.jsonl", "labels/silver_frozen.jsonl",
    ]  # fmt: skip
    assert {json.loads(x)["read"] for x in log} == {"read-2"}


def test_advisory_gives_what_the_pipeline_gives_in_advisory_mode(tmp_path):
    from tests.test_pipeline import WHEN, GoldModel, GoldNLI, labels_of, pipeline

    for case in fx.cases():
        runs = {}
        for mode in ("gate", "advisory"):
            p = pipeline(GoldModel(labels_of(case.case_id)), tmp_path / mode, GoldNLI(),
                         stage2=mode)  # fmt: skip
            runs[mode] = p.decide_case(case, fx.TREE, red_flags=fx.RED_FLAGS, commit="abc1234",
                                       created_at=WHEN).decision  # fmt: skip
        derived = holdout.advisory(runs["gate"], fx.TREE, red_flags=fx.RED_FLAGS, threshold=0.0)
        assert derived.model_dump() == runs["advisory"].model_dump(), case.case_id


def test_read_2_refuses_a_pipeline_that_isnt_gated(repo2, tmp_path):
    with pytest.raises(ValueError, match="runs the pipeline gated"):
        read_2(repo2, tmp_path, stage2="advisory")  # never returns
    assert not (tmp_path / "res").exists()
    assert not (repo2["hashes"].parent / "read.log").exists()  # nothing was opened


def _moved(fixtures, record):
    with fixtures["b0_rules"].open("a", encoding="utf-8", newline="\n") as f:
        f.write("\n")
    return fixtures["b0_rules"]


def _unfrozen_row(fixtures, record):
    freeze_record(record.parent, fixtures, drop="F3/b1")
    return fixtures["b0_rules"]


def _other_rules(fixtures, record):
    other = fixtures["b0_rules"].with_name("b0_rules.copy.json")
    other.write_bytes(fixtures["b0_rules"].read_bytes())
    return other


@pytest.mark.parametrize(
    ("tamper", "says"),
    [
        (_moved, "F3/b0: frozen file fixtures/b0_rules.v0.json changed since 2026-11-18"),
        (_unfrozen_row, "F3/b1: not frozen"),
        (_other_rules, "F3/b0: b0_rules.copy.json isn't one of its frozen files"),
    ],
)
def test_read_2_refuses_a_card_row_that_isnt_as_frozen(repo2, tmp_path, tamper, says):
    with pytest.raises(holdout.HoldoutRefused, match=says):
        read_2(repo2, tmp_path, tamper=tamper)  # never returns
    assert not (tmp_path / "res").exists()
    assert not (repo2["hashes"].parent / "read.log").exists()  # nothing was opened


def test_the_loader_takes_its_paths_from_config_and_the_runner_still_refuses_them():
    from policylens import config

    assert holdout.LABELS == {"gold": config.GOLD_HOLDOUT, "silver": config.SILVER_HOLDOUT}
    assert holdout.CASES.parent == config.CASES_HOLDOUT_DIR
    assert holdout.MANIFESTS.parent == config.CASES_HOLDOUT_DIR
    for path in (holdout.CASES, holdout.MANIFESTS, *holdout.LABELS.values()):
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
