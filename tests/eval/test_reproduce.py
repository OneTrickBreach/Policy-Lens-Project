"""The one-command reproduction (E9.3, WC1) on the fixtures: record once with live (fake)
models, log the three systems, then a check replays everything offline, matches the logged
runs exactly, can run twice, and says so when a number moves."""

import dataclasses
import json

import pytest

from policylens import config
from policylens.data.splits import Assignment
from policylens.eval import reproduce, runner
from policylens.llm import spend
from policylens.llm.cache import DiskCache
from policylens.retrieval.dense import EmbeddingCache
from tests.eval.test_gate import stub_openrouter
from tests.fixtures import pipeline as fx
from tests.llm.test_client import FAKE_KEY
from tests.retrieval.test_dense import FakeEmbedder
from tests.retrieval.test_hybrid import WordOverlap
from tests.test_pipeline import GoldNLI


@pytest.fixture
def suite(tmp_path):
    files = fx.write(tmp_path / "fixtures")
    flags = files["tree"].with_name("red_flags.json")
    flags.write_text(json.dumps({"tree_version": "v0", "red_flags": list(fx.RED_FLAGS)}),
                     encoding="utf-8")  # fmt: skip
    path = tmp_path / "reproduce.json"
    path.write_text(json.dumps({
        "cases_file": str(files["cases"]), "pool": "gold", "labels_file": str(files["gold"]),
        "tree": str(files["tree"]), "red_flags_file": str(flags),
        "b0_rules": str(files["b0_rules"]), "logged": {},
    }), encoding="utf-8")  # fmt: skip
    return reproduce.Suite.load(path)


@pytest.fixture
def offline_checks(monkeypatch):
    """The data version and split checks read the real repository; these tests run on
    fixtures, so they are checked on their own below."""
    monkeypatch.setattr(reproduce, "check_data", lambda: ("fixtures", []))
    monkeypatch.setattr(reproduce, "check_split", lambda suite: ("fixtures", []))
    monkeypatch.setattr(runner, "_dirty", lambda: False)  # not this checkout's state


def test_record_then_log_then_a_check_matches_every_logged_run(suite, tmp_path, monkeypatch,
                                                               offline_checks):  # fmt: skip
    transport, sent = stub_openrouter()
    recorded, work = tmp_path / "repro", tmp_path / "work"
    numbers = reproduce.record(
        suite, work=work, recorded=recorded, embedder=FakeEmbedder(), reranker=WordOverlap(),
        nli=GoldNLI(), llm_cache=DiskCache(tmp_path / "llm"),
        embedding_cache=EmbeddingCache(tmp_path / "e"),
        client_kwargs={"api_key": FAKE_KEY, "transport": transport, "sleep": lambda s: None,
                       "per_minute": 10_000, "budget": spend.Budget()},
    )  # fmt: skip
    assert set(numbers) == {"b1", "pipeline"} and sent
    assert {p.name for p in recorded.iterdir()} == {"models.json", "llm", "embeddings"}

    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(config, "REPO_ROOT", tmp_path)
    # A run is dirty if another run's new folder already sits in evals/results/: log() must
    # run all three before moving any (each run records git_dirty when it starts).
    monkeypatch.setattr(runner, "_dirty", lambda: (tmp_path / "results").exists()
                        and any((tmp_path / "results").iterdir()))  # fmt: skip
    calls = len(sent)
    logged = reproduce.log(suite, work=work, recorded=recorded)
    assert set(logged) == set(reproduce.SYSTEMS)
    configs = [
        json.loads((tmp_path / f / "config.json").read_text("utf-8")) for f in logged.values()
    ]
    assert [c["git_dirty"] for c in configs] == [False, False, False]
    # B1 and the pipeline say they replayed, and which recording; B0 called no model.
    replays = {c["system"]: c["replay"] for c in configs}
    assert replays["b0"] is None
    digest = reproduce.recording_digest(recorded)
    assert all(replays[s]["sha256"] == digest for s in ("b1", "pipeline"))

    suite = dataclasses.replace(suite, logged=logged)
    for _ in range(2):  # a second check works and matches too
        lines, problems = reproduce.check(suite, work=work, recorded=recorded)
        assert problems == [], problems
    assert len(sent) == calls  # logging and checking replayed: no request went out
    assert sum("matches" in line for line in lines) == 3

    # A changed recording is a different input, even where the numbers would agree.
    extra = recorded / "llm" / ("0" * 32 + ".json")
    extra.write_text("{}", encoding="utf-8")
    _, problems = reproduce.check(suite, work=work, recorded=recorded, systems=("b1",))
    assert problems == ["b1: its replay differ from the logged run's"]
    extra.unlink()

    # The docs' tables are written from the logged runs.
    stale = "x\n<!-- BEGIN BASELINES -->\nold\n<!-- END BASELINES -->\n"
    (tmp_path / "README.md").write_text(stale, encoding="utf-8")
    (tmp_path / "results" / "README.md").write_text(
        "<!-- BEGIN CURRENT RUNS -->\nold\n<!-- END CURRENT RUNS -->\n", encoding="utf-8"
    )
    reproduce.write_tables(suite)
    readme = reproduce.block(tmp_path / "README.md", "BASELINES")
    assert readme == reproduce.baseline_table(suite) and "| **B0**" in readme
    index = reproduce.block(tmp_path / "results" / "README.md", "CURRENT RUNS")
    assert "clean" in index and "repro" in index


def test_a_moved_number_is_reported_not_passed(suite, tmp_path, monkeypatch, offline_checks):
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(config, "REPO_ROOT", tmp_path)
    logged = reproduce.log(suite, work=tmp_path / "w", systems=("b0",))
    # The logged run's labels change: one MET leaf becomes NOT_DOCUMENTED.
    rows = suite.labels_file.read_text(encoding="utf-8").splitlines()
    first = json.loads(rows[0]) | {"status": "NOT_DOCUMENTED", "evidence": []}
    suite.labels_file.write_text("\n".join([json.dumps(first), *rows[1:]]) + "\n", "utf-8")
    suite = dataclasses.replace(suite, logged=logged)
    _, problems = reproduce.check(suite, work=tmp_path / "w", systems=("b0",))
    assert any("inputs differ" in p for p in problems)


def test_logging_refuses_a_dirty_tree_and_a_bad_suffix(suite, tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_dirty", lambda: True)
    with pytest.raises(RuntimeError, match="uncommitted changes"):
        reproduce.log(suite, work=tmp_path / "w", systems=("b0",))
    monkeypatch.setattr(runner, "_dirty", lambda: False)
    with pytest.raises(ValueError, match="suffix"):
        reproduce.log(suite, work=tmp_path / "w", systems=("b0",), suffix="no-dash/../x")


def test_a_system_with_no_logged_run_fails_the_check(suite, tmp_path, offline_checks):
    _, problems = reproduce.check(suite, work=tmp_path / "w", systems=("b0",))
    assert problems == ["b0: the suite names no logged run to compare with"]
    gone = dataclasses.replace(suite, logged={"b0": "evals/results/not-there"})
    _, problems = reproduce.check(gone, work=tmp_path / "w", systems=("b0",))
    assert problems == ["b0: its logged run evals/results/not-there isn't there"]


def test_logging_refuses_when_the_data_or_split_check_fails(suite, tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_dirty", lambda: False)
    monkeypatch.setattr(reproduce, "check_data", lambda: ("x", ["a file differs"]))
    monkeypatch.setattr(reproduce, "check_split", lambda suite: ("x", []))
    with pytest.raises(RuntimeError, match="checks fail first"):
        reproduce.log(suite, work=tmp_path / "w", systems=("b0",))


def test_the_readme_and_the_results_index_show_the_logged_runs():
    # `reproduce.py --log` writes both; a re-log that skips them fails here and in CI.
    s = reproduce.suites()
    root = reproduce.config.REPO_ROOT
    assert reproduce.block(root / "README.md", "BASELINES") == reproduce.baseline_table(s)
    index = root / "evals" / "results" / "README.md"
    assert reproduce.block(index, "CURRENT RUNS") == reproduce.current_runs(s)


def test_the_split_check_finds_a_case_outside_its_partition(suite):
    cases = [json.loads(r) for r in suite.cases_file.read_text("utf-8").splitlines() if r.strip()]
    partition = suite.cases_file.stem

    def assignment(case, part):
        return Assignment("p", case["case_id"], "", part, case["pool"], 0)

    right = [assignment(c, partition) for c in cases]
    assert reproduce.check_split(suite, right)[1] == []
    wrong = [assignment(cases[0], "train"), *right[1:]]
    assert "not where the split puts them" in reproduce.check_split(suite, wrong)[1][0]
    # A partition's own spare filling a rejected slot is allowed, and counted.
    spare = [Assignment("p", cases[0]["case_id"], "", partition, "spare", 9), *right[1:]]
    line, found = reproduce.check_split(suite, spare)
    assert found == [] and "1 are" in line
    other_pool = "silver" if cases[0]["pool"] == "gold" else "gold"
    swapped = [Assignment("p", cases[0]["case_id"], "", partition, other_pool, 0), *right[1:]]
    assert reproduce.check_split(suite, swapped)[1]


def test_the_committed_suite_is_validations_silver_pool_from_committed_files():
    s = reproduce.Suite.load()
    assert (s.cases_file.name, s.pool, s.labels_file.name) == (
        "validation.jsonl", "silver", "silver_dev.jsonl"
    )  # fmt: skip
    assert all(p.is_file() for p in (s.cases_file, s.labels_file, s.tree, s.b0_rules))
    assert s.recording.name == "repro" and s.unblinded == ()


def test_the_gold_suite_is_validations_gold_pool_with_the_unblinded_annotator_last():
    # WC12: the same cases file and tree, the settled gold labels, its own recording; the
    # unblinded annotator's spans come after a blind one's (D-033), as in the CI gate.
    silver, gold = reproduce.suites()
    assert (gold.cases_file, gold.tree, gold.b0_rules) == (silver.cases_file, silver.tree,
                                                           silver.b0_rules)  # fmt: skip
    assert (gold.pool, gold.labels_file.name, gold.unblinded) == ("gold", "dev.jsonl", ("ishan",))
    assert gold.recording.name == "repro-gold" and gold.recording.is_dir()
    assert reproduce.inputs(gold).unblinded == ["ishan"]
    assert set(gold.logged) == set(reproduce.SYSTEMS)


def test_checking_several_suites_runs_the_split_once_and_names_each_pool(
    suite, tmp_path, offline_checks
):
    lines, problems = reproduce.check([suite, suite], work=tmp_path / "w", systems=("b0",))
    assert sum(line.startswith("Split:") for line in lines) == 1
    assert sum("Gold labels" in line for line in lines) == 2
    assert problems == ["gold: b0: the suite names no logged run to compare with"] * 2
