"""The eval runner on the fixtures: B0 and B1 end to end, holdout refused, runs never lost."""

import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from policylens import decide
from policylens.criteria import tree as criteria_tree
from policylens.eval import runner
from policylens.eval.runner import Inputs
from policylens.extract import spans
from policylens.schemas import CriteriaTree
from tests.baselines.test_b1 import GoldModel
from tests.extract.test_spans import Reply
from tests.fixtures import pipeline as fx

NOW = datetime(2026, 10, 28, 23, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def files(tmp_path):
    return fx.write(tmp_path / "fixtures")


def inputs(files, **overrides):
    base = dict(tree=files["tree"], cases=[files["cases"]], red_flags=fx.RED_FLAGS,
                labels={"gold": files["gold"]}, b0_rules=files["b0_rules"])  # fmt: skip
    return Inputs(**(base | overrides))


def read(out, name):
    text = (out / name).read_text(encoding="utf-8")
    if name.endswith(".jsonl"):
        return [json.loads(line) for line in text.splitlines()]
    return json.loads(text)


class PerCase:
    """A perfect extractor for whichever fixture case it's asked about."""

    def __init__(self):
        self.gold = fx.gold()

    def generate(self, messages, **kwargs):
        prompt = messages[-1]["content"]
        labels = [g for g in self.gold if all(e.span.quote in prompt for e in g.evidence)]
        return GoldModel(labels).generate(messages, **kwargs)


def test_b0_runs_end_to_end_and_writes_every_file(files, tmp_path):
    out = runner.run("b0", inputs(files), name="b0-fixture", out_root=tmp_path / "results",
                     commit="abc1234", now=NOW)  # fmt: skip
    assert out.name == "2026-10-28-b0-fixture"
    assert {p.name for p in out.iterdir()} == {
        "config.json", "metrics.json", "decisions.jsonl", "trace.jsonl"
    }  # fmt: skip
    config, result = read(out, "config.json"), read(out, "metrics.json")
    assert config["system"] == "b0" and config["git_sha"] == "abc1234"
    assert len(config["inputs"]) == 4 and all(len(h) == 64 for h in config["inputs"].values())
    gold = result["pools"]["gold"]
    assert gold["cases"] == 7 and gold["span_validity"]["point"] == 1.0
    assert gold["gold_outcomes"] == {
        "AUTO_APPROVE": 4, "ESCALATE": 2, "INSUFFICIENT_DOCUMENTATION": 1
    }  # fmt: skip
    assert len(read(out, "decisions.jsonl")) == 7


def test_b0_falls_for_the_contradiction_the_floor_is_meant_to_show(files, tmp_path):
    # Two notes disagree about PT; B0 sees "six weeks" and approves. Gold says escalate.
    out = runner.run("b0", inputs(files), name="b0", out_root=tmp_path, commit="abc1234",
                     now=NOW)  # fmt: skip
    decided = {d["case_id"]: d["outcome"] for d in read(out, "decisions.jsonl")}
    assert decided["fx-07-contradiction"] == "AUTO_APPROVE"
    far = read(out, "metrics.json")["pools"]["gold"]["false_approval_rate"]
    assert far["successes"] >= 1


def test_b1_with_a_perfect_extractor_scores_perfectly(files, tmp_path):
    out = runner.run("b1", inputs(files), name="b1", out_root=tmp_path, client=PerCase(),
                     commit="abc1234", now=NOW)  # fmt: skip
    gold = read(out, "metrics.json")["pools"]["gold"]
    assert gold["decision_accuracy"]["overall"]["point"] == 1.0
    assert gold["evidence_recall"]["overall"]["point"] == 1.0
    assert gold["false_approval_rate"]["successes"] == 0
    trace = read(out, "trace.jsonl")
    assert len(trace) == 7 and not any(t["failed"] for t in trace)
    assert read(out, "metrics.json")["extraction_failures"] == 0


class UnreadableFirst(PerCase):
    """PerCase, but each request's first draw (no retry seed) is an unreadable answer."""

    def generate(self, messages, **kwargs):
        if (kwargs.get("seed") or 0) < spans.RETRY_SEED:
            return Reply('{"evidence": [')
        return super().generate(messages, **kwargs)


def test_an_unreadable_answer_sent_again_is_counted_in_the_trace_and_metrics(files, tmp_path):
    out = runner.run("b1", inputs(files), name="b1", out_root=tmp_path, client=UnreadableFirst(),
                     commit="abc1234", now=NOW)  # fmt: skip
    trace, result = read(out, "trace.jsonl"), read(out, "metrics.json")
    assert all(t["retried"].startswith("unparseable") and not t["failed"] for t in trace)
    assert (result["extraction_retries"], result["extraction_failures"]) == (7, 0)
    assert result["pools"]["gold"]["decision_accuracy"]["overall"]["point"] == 1.0


SILVER = {"fx-05-silent", "fx-06-copy-forward"}


def split_pools(files, pool="silver"):
    """Move two fixture cases to another pool, with their labels in a file of their own."""
    rows = files["cases"].read_text(encoding="utf-8").splitlines()
    rows = [
        r.replace('"pool":"gold"', f'"pool":"{pool}"') if json.loads(r)["case_id"] in SILVER else r
        for r in rows
    ]
    files["cases"].write_text("\n".join(rows) + "\n", encoding="utf-8")
    labels = files["gold"].read_text(encoding="utf-8").splitlines()
    silver = files["gold"].with_name(f"{pool}_dev.jsonl")
    keep = [r for r in labels if json.loads(r)["case_id"] not in SILVER]
    files["gold"].write_text("\n".join(keep) + "\n", encoding="utf-8")
    silver.write_text("\n".join(r for r in labels if r not in keep) + "\n", encoding="utf-8")
    return silver


def test_the_pipeline_runs_end_to_end_through_the_runner(files, tmp_path):
    from tests.test_pipeline import GoldNLI, pipeline

    out = runner.run("pipeline", inputs(files), name="v0", out_root=tmp_path,
                     commit="abc1234", now=NOW, pipeline=pipeline(PerCase(), tmp_path / "e",
                                                                   GoldNLI()))  # fmt: skip
    gold = read(out, "metrics.json")["pools"]["gold"]
    assert gold["decision_accuracy"]["overall"]["point"] == 1.0
    assert gold["false_approval_rate"]["successes"] == 0
    trace = read(out, "trace.jsonl")
    assert all(len(t["candidates_per_sample"]) == 3 for t in trace)
    assert read(out, "config.json")["models"]["stage2"] == "gold-nli@0"


def test_gold_and_silver_are_each_scored_on_their_own_cases(files, tmp_path):
    silver = split_pools(files)
    two = inputs(files, labels={"gold": files["gold"], "silver": silver})
    out = runner.run("b0", two, name="b0", out_root=tmp_path, commit="abc1234", now=NOW)
    pools = read(out, "metrics.json")["pools"]
    assert (pools["gold"]["cases"], pools["silver"]["cases"]) == (5, 2)
    assert pools["silver"]["coverage"]["n"] == 2


def test_labels_for_another_pools_cases_are_refused(files, tmp_path):
    # Review: silver-pool cases passed with --gold used to be scored as gold.
    silver = split_pools(files)
    wrong = inputs(files, labels={"gold": silver})
    with pytest.raises(ValueError, match="aren't gold-pool cases"):
        runner.run("b0", wrong, name="x", out_root=tmp_path, commit="abc1234", now=NOW)


def silver_with_other_partitions(files):
    """The silver labels plus one for a case outside the run, as silver_dev.jsonl holds
    train and dev-test labels beside validation's."""
    silver = split_pools(files)
    rows = silver.read_text(encoding="utf-8").splitlines()
    first = json.loads(rows[0])["case_id"]
    elsewhere = [json.dumps(json.loads(r) | {"case_id": "fx-another-partition"})
                 for r in rows if json.loads(r)["case_id"] == first]  # fmt: skip
    silver.write_text("\n".join([*rows, *elsewhere]) + "\n", encoding="utf-8")
    return silver, len(rows), len(elsewhere)


def test_a_pool_runs_its_cases_from_the_committed_files_as_they_are(files, tmp_path):
    silver, n, extra = silver_with_other_partitions(files)
    run = inputs(files, labels={"silver": silver}, pools=["silver"])
    out = runner.run("b0", run, name="x", out_root=tmp_path, commit="abc1234", now=NOW)
    config = read(out, "config.json")
    assert config["cases"] == 2 and len(read(out, "decisions.jsonl")) == 2
    assert config["pools"] == ["silver"] and config["labels_kept"] == {"silver": [n, n + extra]}
    assert read(out, "metrics.json")["pools"]["silver"]["cases"] == 2


def test_without_a_pool_labels_for_cases_outside_the_run_are_still_refused(files, tmp_path):
    silver, _, _ = silver_with_other_partitions(files)
    with pytest.raises(ValueError, match="aren't silver-pool cases"):
        runner.run("b0", inputs(files, labels={"silver": silver}), name="x", out_root=tmp_path,
                   commit="abc1234", now=NOW)  # fmt: skip


def test_a_pool_still_refuses_wrong_labels_and_labels_for_a_pool_it_doesnt_run(files, tmp_path):
    split_pools(files)
    with pytest.raises(ValueError, match="no silver labels"):  # gold labels passed as silver
        runner.run("b0", inputs(files, labels={"silver": files["gold"]}, pools=["silver"]),
                   name="x", out_root=tmp_path, commit="abc1234", now=NOW)  # fmt: skip
    with pytest.raises(ValueError, match="keeps only"):
        runner.load(inputs(files, labels={"gold": files["gold"]}, pools=["silver"]))
    with pytest.raises(ValueError, match="pools must be"):
        runner.load(inputs(files, pools="silver"))


def test_every_run_records_its_seed_and_environment(files, tmp_path):
    from policylens import repro

    out = runner.run("b0", inputs(files), name="x", out_root=tmp_path, commit="abc1234", now=NOW)
    config = read(out, "config.json")
    assert config["seed"] == repro.SEED
    env = config["environment"]
    assert env["python"].startswith("3.12.") and len(env["uv_lock_sha256"]) == 64
    assert {"os", "machine", "cpus", "numpy"} <= set(env)


def test_a_pool_case_with_no_labels_is_refused_not_dropped(files, tmp_path):
    rows = files["gold"].read_text(encoding="utf-8").splitlines()
    files["gold"].write_text(
        "\n".join(r for r in rows if json.loads(r)["case_id"] != "fx-01-clean") + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="no gold labels"):
        runner.run("b0", inputs(files), name="x", out_root=tmp_path, commit="abc1234", now=NOW)


def test_an_unknown_pool_name_is_refused(files, tmp_path):
    with pytest.raises(ValueError, match="label pools"):
        runner.run("b0", inputs(files, labels={"golden": files["gold"]}), name="x",
                   out_root=tmp_path, commit="abc1234", now=NOW)  # fmt: skip


def test_the_run_is_never_written_into_a_holdout_folder(files, tmp_path):
    # Review: --out and --name weren't checked; only the inputs were.
    with pytest.raises(PermissionError):
        runner.run("b0", inputs(files), name="x", out_root=tmp_path / "data" / "cases" /
                   "holdout", commit="abc1234", now=NOW)  # fmt: skip
    for bad in ["../escape", "a/b", "..", "with space", ""]:
        with pytest.raises(ValueError, match="run name"):
            runner.run("b0", inputs(files), name=bad, out_root=tmp_path, commit="a" * 7,
                       now=NOW)  # fmt: skip
    with pytest.raises(PermissionError):
        runner.run("b0", inputs(files), name="silver_holdout", out_root=tmp_path,
                   commit="a" * 7, now=NOW)  # fmt: skip


def test_a_holdout_label_file_under_another_name_is_refused(files, tmp_path, monkeypatch):
    # Review: a hard link named dev_copy.jsonl passed the name check. A stand-in plays the
    # guarded file here; the real one is never touched by tests.
    guarded = tmp_path / "standin_holdout_labels.jsonl"
    guarded.write_text(files["gold"].read_text(encoding="utf-8"), encoding="utf-8")
    alias = tmp_path / "dev_copy.jsonl"
    try:
        alias.hardlink_to(guarded)
    except OSError:
        pytest.skip("this filesystem has no hard links")
    monkeypatch.setattr(runner, "_GUARDED_FILES", (guarded,))
    with pytest.raises(PermissionError, match="D-008"):
        runner.run("b0", inputs(files, labels={"gold": alias}), name="x", out_root=tmp_path,
                   commit="abc1234", now=NOW)  # fmt: skip


@pytest.mark.parametrize(
    ("flags", "error"), [("", TypeError), ("C1.red_flag", TypeError), (["C9.nope"], ValueError)]
)
def test_bad_red_flags_fail_before_any_llm_call(files, tmp_path, flags, error):
    # Re-check: "" silently meant no red flags, and a bad ID surfaced only after a B1 call.
    class Counting(PerCase):
        calls = 0

        def generate(self, messages, **kwargs):
            Counting.calls += 1
            return super().generate(messages, **kwargs)

    with pytest.raises(error):
        runner.run("b1", inputs(files, red_flags=flags), name="x", out_root=tmp_path,
                   client=Counting(), commit="abc1234", now=NOW)  # fmt: skip
    assert Counting.calls == 0


def test_a_run_name_ending_in_a_dot_is_refused(files, tmp_path):
    with pytest.raises(ValueError, match="run name"):
        runner.run("b0", inputs(files), name="b0.", out_root=tmp_path, commit="a" * 7, now=NOW)


def test_red_flags_are_required_and_recorded(files, tmp_path):
    with pytest.raises(TypeError):
        Inputs(tree=files["tree"], cases=[files["cases"]])  # no red_flags
    out = runner.run("b0", inputs(files), name="b0", out_root=tmp_path, commit="abc1234",
                     now=NOW)  # fmt: skip
    config = read(out, "config.json")
    assert config["red_flags"] == [fx.RED]
    assert all("\\" not in path for path in config["inputs"])  # portable, forward slashes


def test_a_holdout_path_is_refused_before_it_is_opened(files, tmp_path):
    hidden = tmp_path / "cases" / "holdout" / "cases.jsonl"  # never created: never opened
    with pytest.raises(PermissionError, match="D-008"):
        runner.run("b0", inputs(files, cases=[hidden]), name="x", out_root=tmp_path,
                   commit="abc1234", now=NOW)  # fmt: skip
    with pytest.raises(PermissionError):
        runner.refuse_holdout(tmp_path / "gold" / "Silver_HOLDOUT.jsonl")
    with pytest.raises(PermissionError):
        runner.refuse_holdout(tmp_path / "data" / "cases" / "HoldOut" / "x.jsonl")
    # A folder that merely contains the word (pytest names this one after the test) is fine.
    assert runner.refuse_holdout(tmp_path / "x.jsonl")


def test_a_holdout_case_in_a_dev_file_is_refused(files, tmp_path):
    rows = files["cases"].read_text(encoding="utf-8").splitlines()
    rows[0] = rows[0].replace('"split":"dev"', '"split":"holdout"')
    files["cases"].write_text("\n".join(rows) + "\n", encoding="utf-8")
    with pytest.raises(PermissionError, match="outside the dev split"):
        runner.run("b0", inputs(files), name="x", out_root=tmp_path, commit="abc1234", now=NOW)


def test_a_run_is_never_overwritten(files, tmp_path):
    kwargs = dict(name="b0", out_root=tmp_path, commit="abc1234", now=NOW)
    runner.run("b0", inputs(files), **kwargs)
    with pytest.raises(FileExistsError):
        runner.run("b0", inputs(files), **kwargs)


def test_outputs_are_lf_only(files, tmp_path):
    out = runner.run("b0", inputs(files), name="b0", out_root=tmp_path, commit="abc1234",
                     now=NOW)  # fmt: skip
    for f in out.iterdir():
        assert b"\r" not in f.read_bytes(), f.name


def test_unknown_systems_and_missing_rules_are_errors(files, tmp_path):
    with pytest.raises(ValueError, match="unknown system"):
        runner.run("b9", inputs(files), name="x", out_root=tmp_path, commit="a" * 7, now=NOW)
    with pytest.raises(ValueError, match="rules"):
        runner.run("b0", inputs(files, b0_rules=None), name="y", out_root=tmp_path,
                   commit="a" * 7, now=NOW)  # fmt: skip


def test_the_red_flags_file_must_be_for_the_same_tree_version(tmp_path, files):
    good = tmp_path / "red_flags.v0.json"
    good.write_text(json.dumps({"tree_version": "v0", "red_flags": [fx.RED]}), encoding="utf-8")
    assert runner.red_flags_from_file(good, files["tree"]) == [fx.RED]
    stale = tmp_path / "red_flags.v1.json"
    stale.write_text(json.dumps({"tree_version": "v1", "red_flags": [fx.RED]}), encoding="utf-8")
    with pytest.raises(ValueError, match="for tree 'v1'"):
        runner.red_flags_from_file(stale, files["tree"])
    broken = tmp_path / "red_flags.bad.json"
    broken.write_text(json.dumps({"tree_version": "v0", "red_flags": "C1"}), encoding="utf-8")
    with pytest.raises(ValueError, match="list of leaf IDs"):
        runner.red_flags_from_file(broken, files["tree"])


def test_unblinded_annotators_are_recorded_counted_and_checked(files, tmp_path):
    # D-033. The fixture's one annotator plays the unblinded one, so every label is theirs.
    kwargs = dict(out_root=tmp_path, commit="abc1234", now=NOW)
    out = runner.run("b0", inputs(files, unblinded=["test-fixture"]), name="b0", **kwargs)
    assert read(out, "config.json")["unblinded"] == ["test-fixture"]
    assert read(out, "metrics.json")["pools"]["gold"]["labels_from_unblinded"] == len(fx.gold())
    plain = runner.run("b0", inputs(files), name="b0-plain", **kwargs)
    assert "labels_from_unblinded" not in read(plain, "metrics.json")["pools"]["gold"]
    with pytest.raises(ValueError, match="labeled nothing"):  # a mistyped handle
        runner.run("b0", inputs(files, unblinded=["test-fixtrue"]), name="x", **kwargs)
    with pytest.raises(TypeError):  # one string, not a list of handles
        runner.run("b0", inputs(files, unblinded="test-fixture"), name="y", **kwargs)


def as_v1(files, path, **changes):
    """The fixture tree as v1, written to `path`."""
    tree = CriteriaTree.model_validate_json(files["tree"].read_text(encoding="utf-8"))
    tree = tree.model_copy(update={"tree_version": "v1", **changes})
    path.write_text(tree.model_dump_json(), encoding="utf-8")
    return tree


def test_a_tree_past_v0_runs_only_as_track_a_froze_it(files, tmp_path):
    # D-032. The record is Track A's frozen.json format: version -> hash, red flags, date.
    path, record = tmp_path / "criteria_tree.v1.json", tmp_path / "frozen.json"
    tree = as_v1(files, path)
    v1 = inputs(files, tree=path, frozen=record)
    with pytest.raises(ValueError, match="isn't frozen"):
        runner.load(v1)
    entry = {"tree_sha256": decide.tree_sha256(tree), "red_flags": list(fx.RED_FLAGS),
             "policy_document_id": tree.policy_document_id, "frozen_on": "2026-11-01"}  # fmt: skip
    record.write_text(json.dumps({"v1": entry}), encoding="utf-8")
    out = runner.run("b1", v1, name="b1-v1", out_root=tmp_path / "runs", client=PerCase(),
                     commit="abc1234", now=NOW)  # fmt: skip
    config = read(out, "config.json")
    assert (config["tree_sha256"], config["tree_frozen_on"]) == (entry["tree_sha256"], "2026-11-01")
    with pytest.raises(ValueError, match="red flags"):  # the hash doesn't cover them
        runner.load(inputs(files, tree=path, frozen=record, red_flags=[]))
    edited = tmp_path / "edited.json"
    as_v1(files, edited, policy_version="edited after the freeze")
    with pytest.raises(ValueError, match="hash differs"):
        runner.load(inputs(files, tree=edited, frozen=record))


def test_v0_predates_the_freeze_and_needs_no_record(files, tmp_path):
    out = runner.run("b0", inputs(files, frozen=tmp_path / "none.json"), name="b0",
                     out_root=tmp_path, commit="abc1234", now=NOW)  # fmt: skip
    config = read(out, "config.json")
    assert config["tree_frozen_on"] is None and len(config["tree_sha256"]) == 64


def test_every_tree_track_a_froze_passes_the_runners_check():
    # The committed files, not a fixture: Track A's freeze (D-035) and this runner agree.
    frozen = json.loads(runner.FROZEN.read_text(encoding="utf-8"))
    assert "v1" in frozen
    for version, entry in frozen.items():
        _, tree_path, flags_path = criteria_tree.paths(version)
        tree = criteria_tree.load_tree(tree_path)
        flags = runner.red_flags_from_file(flags_path, tree_path)
        decide.check_red_flags(tree, flags)
        assert runner.check_frozen(tree, flags, runner.FROZEN) == entry
        assert entry["policy_document_id"] == tree.policy_document_id


def test_the_command_line_takes_the_adversarial_pool_and_unblinded(files, tmp_path, capsys):
    # B10.1's copies are scored on their own pool, from data/gold/adversarial_dev.jsonl.
    adversarial = split_pools(files, pool="adversarial")
    spec = importlib.util.spec_from_file_location("run_eval", ROOT / "scripts" / "run_eval.py")
    run_eval = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run_eval)
    code = run_eval.main([
        "b0", "--tree", str(files["tree"]), "--cases", str(files["cases"]),
        "--red-flags", fx.RED, "--gold", str(files["gold"]), "--adversarial", str(adversarial),
        "--unblinded", "test-fixture", "--rules", str(files["b0_rules"]), "--name", "cli",
        "--out", str(tmp_path / "runs"),
    ])  # fmt: skip
    assert code == 0
    (out,) = (tmp_path / "runs").iterdir()
    pools = read(out, "metrics.json")["pools"]
    assert (pools["gold"]["cases"], pools["adversarial"]["cases"]) == (5, 2)
    assert read(out, "config.json")["unblinded"] == ["test-fixture"]


def dropped_list(tmp_path, *ids):
    """A scored-pool list in Track B's format (labels/adversarial_pool.py)."""
    path = tmp_path / "adversarial_dropped.json"
    path.write_text(json.dumps({"copies": [{"case_id": i} for i in ids]}), encoding="utf-8")
    return path


@pytest.mark.parametrize("pools", [("gold", "adversarial"), ()])
def test_an_adversarial_run_leaves_out_the_copies_the_scored_pool_drops(files, tmp_path, pools):
    # B10.1: a copy whose gold-derived outcome isn't its transform's is neither run nor scored,
    # with --pool (its labels drop out with the run's other strays) and without it.
    adversarial = split_pools(files, pool="adversarial")
    listed = dropped_list(tmp_path, "fx-05-silent", "lbp-not-in-this-run")
    out = runner.run("b0", inputs(files, labels={"gold": files["gold"], "adversarial": adversarial},
                                  pools=pools, adversarial_dropped=listed),
                     name="adv", out_root=tmp_path / "runs", commit="abc1234", now=NOW)  # fmt: skip
    config, pools_out = read(out, "config.json"), read(out, "metrics.json")["pools"]
    assert config["cases"] == 6 and pools_out["adversarial"]["cases"] == 1
    assert "fx-05-silent" not in {d["case_id"] for d in read(out, "decisions.jsonl")}
    assert config["adversarial_dropped"] == ["fx-05-silent"]
    assert config["inputs"][runner._portable(listed)] == runner._sha256(listed)
    rows = [json.loads(r)["case_id"] for r in adversarial.read_text(encoding="utf-8").splitlines()]
    kept = [rows.count("fx-06-copy-forward"), len(rows)]
    assert config["labels_kept"] == ({"gold": [len(fx.gold()) - len(rows)] * 2,
                                      "adversarial": kept} if pools else None)  # fmt: skip


def test_an_adversarial_run_without_the_scored_pools_list_is_refused(files, tmp_path):
    adversarial = split_pools(files, pool="adversarial")
    with pytest.raises(FileNotFoundError, match="scored pool's list"):
        runner.run("b0", inputs(files, labels={"adversarial": adversarial}, pools=("adversarial",),
                                adversarial_dropped=tmp_path / "none.json"),
                   name="adv", out_root=tmp_path / "runs", commit="abc1234", now=NOW)  # fmt: skip
    assert not (tmp_path / "runs").exists()  # refused before anything was decided or written


def test_a_run_without_the_adversarial_pool_never_reads_the_list(files, tmp_path):
    # Every logged gold and silver run keeps the config it had: no list, no new key.
    out = runner.run("b0", inputs(files, adversarial_dropped=tmp_path / "none.json"), name="b0",
                     out_root=tmp_path, commit="abc1234", now=NOW)  # fmt: skip
    config = read(out, "config.json")
    assert "adversarial_dropped" not in config and len(config["inputs"]) == 4


def test_every_section_11_1_metric_lands_in_the_run_with_each_cases_time_and_cost(files, tmp_path):
    # C9.1: B1 with a perfect extractor cites exactly the gold spans, so every stage-2 count
    # is known: 18 accepted spans, 8 of them refutations, and fx-04's red flag approved.
    out = runner.run("b1", inputs(files), name="b1", out_root=tmp_path, client=PerCase(),
                     commit="abc1234", now=NOW)  # fmt: skip
    result = read(out, "metrics.json")
    gold = result["pools"]["gold"]
    counts = {k: (gold[k]["successes"], gold[k]["n"]) for k in (
        "support_precision", "refuting_citation_precision", "escalation_precision",
        "red_flag_false_holds")}  # fmt: skip
    # B1's verdicts are its own (D-025), so support precision counts none of them.
    assert counts == {"support_precision": (0, 0), "refuting_citation_precision": (8, 8),
                      "escalation_precision": (2, 2), "red_flag_false_holds": (0, 1)}  # fmt: skip
    assert "near_miss_catch_rate" not in gold  # no manifests given
    assert "near_misses_planted" not in gold
    trace = read(out, "trace.jsonl")
    assert all(t["cost_usd"] == 0 and t["seconds"] >= 0 for t in trace)
    assert result["cost_and_latency"]["cases"] == 7
    assert result["cost_and_latency"]["cost_usd_total"] == 0


def test_manifests_give_the_silver_pool_a_near_miss_catch_rate(files, tmp_path):
    from tests.eval.test_metrics_c91 import manifest

    silver = split_pools(files)
    case = next(c for c in fx.cases() if c.case_id == "fx-06-copy-forward")
    planted = files["cases"].with_name("manifests.jsonl")
    m = manifest(case, "Completed five weeks of supervised physical therapy")
    planted.write_text(m.model_dump_json() + "\n", encoding="utf-8")
    run = inputs(files, labels={"gold": files["gold"], "silver": silver}, manifests=planted)
    out = runner.run("b1", run, name="b1", out_root=tmp_path, client=PerCase(),
                     commit="abc1234", now=NOW)  # fmt: skip
    pools = read(out, "metrics.json")["pools"]
    # B1 has no stage 2, so the near-miss it cites never reaches one.
    assert pools["silver"]["near_miss_catch_rate"]["n"] == 0
    assert pools["silver"]["near_misses_planted"] == 1  # planted, so the 0 is visible
    assert "near_miss_catch_rate" not in pools["gold"]
    assert any(p.endswith("manifests.jsonl") for p in read(out, "config.json")["inputs"])


@pytest.fixture
def classical_row(monkeypatch):
    """Card F3's classical row as another track would write it: a factory inside policylens
    that takes the model's file. Here it is a perfect model that ignores the file."""
    import sys
    import types

    from tests.baselines.test_classical import GoldClassical

    module = types.ModuleType("policylens._fake_classical_run")
    module.make = lambda path: GoldClassical()
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return f"{module.__name__}:make"


@pytest.fixture
def classical_weights(tmp_path, monkeypatch):
    """The model's file, and an operating point recorded for the model it names, so rule 5
    lets its would-be approvals through, as it will once Track B records the row's point."""
    import hashlib

    from policylens.decide import thresholds

    weights = tmp_path / "classical.json"
    weights.write_text("{}", encoding="utf-8")
    name = f"classical-gold@{hashlib.sha256(b'{}').hexdigest()[:12]}"
    monkeypatch.setitem(thresholds.OPERATING_POINTS, f"baseline:{name}", 0.0)
    return weights, name


def test_the_classical_system_runs_and_records_its_hook(files, tmp_path, classical_row,
                                                        classical_weights):  # fmt: skip
    weights, name = classical_weights
    out = runner.run("classical", inputs(files, classical=classical_row, classical_arg=weights),
                     name="classical", out_root=tmp_path / "runs", commit="abc1234",
                     now=NOW)  # fmt: skip
    config, gold = read(out, "config.json"), read(out, "metrics.json")["pools"]["gold"]
    assert config["system"] == "classical"
    assert config["models"] == {"classical": f"baseline:{name}"}  # named by its weights
    assert config["plugin"]["hook"] == "classical" and config["plugin"]["spec"] == classical_row
    assert config["plugin"]["arg"] in config["inputs"]  # the model's file, by its hash
    assert gold["false_approval_rate"]["successes"] == 0 and gold["cases"] == 7
    from policylens.eval.derive import derive_outcomes

    expected = derive_outcomes(fx.TREE, fx.gold(), red_flags=fx.RED_FLAGS)
    assert {d["case_id"]: d["outcome"] for d in read(out, "decisions.jsonl")} == expected


def test_the_classical_system_needs_its_model_and_other_runs_record_no_hook(files, tmp_path):
    with pytest.raises(ValueError, match="needs its model"):
        runner.run("classical", inputs(files), name="c", out_root=tmp_path, commit="abc1234",
                   now=NOW)  # fmt: skip
    out = runner.run("b0", inputs(files), name="b0", out_root=tmp_path, commit="abc1234", now=NOW)
    assert "plugin" not in read(out, "config.json")  # other systems' configs are unchanged
    assert runner._plugin("pipeline", inputs(files, scorer="policylens.x:y")) == {
        "hook": "scorer", "spec": "policylens.x:y", "arg": None}  # fmt: skip
    assert runner._plugin("b1", inputs(files, scorer="policylens.x:y")) is None


def test_the_command_line_runs_the_classical_system_and_checks_flags(
    files, tmp_path, classical_row, classical_weights
):
    weights = str(classical_weights[0])
    spec = importlib.util.spec_from_file_location("run_eval", ROOT / "scripts" / "run_eval.py")
    run_eval = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run_eval)
    base = ["--tree", str(files["tree"]), "--cases", str(files["cases"]), "--red-flags",
            fx.RED, "--gold", str(files["gold"]), "--out", str(tmp_path / "runs")]  # fmt: skip
    assert run_eval.main(["classical", *base, "--classical", classical_row, "--classical-arg",
                          weights, "--name", "c"]) == 0  # fmt: skip
    (out,) = (tmp_path / "runs").iterdir()
    assert read(out, "config.json")["plugin"]["spec"] == classical_row
    for wrong in (["classical", "--name", "x"],
                  ["classical", "--classical", classical_row, "--name", "x"],  # no weights file
                  ["pipeline", "--scorer", "policylens.x:y", "--name", "x"],
                  ["b0", "--rules", str(files["b0_rules"]), "--classical", classical_row,
                   "--name", "x"],
                  ["b0", "--rules", str(files["b0_rules"]), "--scorer", "policylens.x:y",
                   "--name", "x"],
                  ["pipeline", "--scorer-arg", str(files["tree"]), "--name", "x"]):  # fmt: skip
        with pytest.raises(SystemExit) as stop:
            run_eval.main([*wrong[:1], *base, *wrong[1:]])
        assert stop.value.code == 2
