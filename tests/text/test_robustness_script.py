"""scripts/robustness_probes.py (A12.1, D-063) on hand-written cases only."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from policylens.config import REPO_ROOT
from policylens.eval import runner
from policylens.schemas import Decision
from policylens.schemas.results import MissingItem
from tests.schemas import factories as f
from tests.text.test_probes import CID, _case, _labels

RULES = "policylens/baselines/rules/b0_rules.v2.json"


def _script():
    path = REPO_ROOT / "scripts" / "robustness_probes.py"
    spec = importlib.util.spec_from_file_location("robustness_probes", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rp = _script()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sources(tmp_path):
    case = _case()
    validation, gold = tmp_path / "validation.jsonl", tmp_path / "gold.jsonl"
    validation.write_text(case.model_dump_json() + "\n", encoding="utf-8", newline="\n")
    gold.write_text("".join(g.model_dump_json() + "\n" for g in _labels(case)),
                    encoding="utf-8", newline="\n")  # fmt: skip
    return validation, gold


def test_make_writes_the_same_files_every_time_from_validation_only(tmp_path):
    validation, gold = _sources(tmp_path)
    out = tmp_path / "probes"
    made = rp.make(out, validation, {"gold": gold}, validation)
    assert sorted(made) == sorted(rp.probes.PROBES)
    first = {p: _sha(p) for p in out.rglob("*.jsonl")}
    assert len(first) == 2 * len(made)  # each probe's cases and gold labels
    rp.make(out, validation, {"gold": gold}, validation)
    assert {p: _sha(p) for p in out.rglob("*.jsonl")} == first
    for probe, rec in made.items():
        assert rec["files"] == {
            n: _sha(out / probe / n) for n in ("validation.jsonl", "gold.jsonl")
        }
        assert json.loads((out / probe / "PROBE.json").read_text(encoding="utf-8")) == rec
    other = tmp_path / "dev-test.jsonl"
    other.write_bytes(validation.read_bytes())
    with pytest.raises(PermissionError, match="validation cases only"):
        rp.make(out, other, {"gold": gold}, validation)


def _result(status: str, cid: str):
    """MET with the factory's supporting quote; any other status with none."""
    return f.result(status, cid=cid, ev=None if status == "MET" else [])


def _decision(case_id: str, outcome: str, c2: str = "MET", c4: str = "NOT_DOCUMENTED") -> Decision:
    results = [_result(c2, "C2.conservative"), _result(c4, "C4.rf_trauma")]
    missing = [MissingItem(criterion_id="C2.conservative", description="the care record")]
    d = f.decision(outcome, results, missing if outcome == "INSUFFICIENT_DOCUMENTATION" else None)
    return Decision.model_validate({**d.model_dump(mode="json"), "case_id": case_id})


def test_flips_count_outcomes_statuses_and_approvals():
    base = {"a": _decision("a", "ESCALATE"), "b": _decision("b", "AUTO_APPROVE"),
            "c": _decision("c", "ESCALATE")}  # fmt: skip
    arm = {"a": _decision("a", "AUTO_APPROVE"), "b": _decision("b", "AUTO_APPROVE", c4="MET"),
           "c": _decision("c", "INSUFFICIENT_DOCUMENTATION", c2="NOT_DOCUMENTED")}  # fmt: skip
    got = rp._flips(base, arm, ["a", "b", "c"])
    assert (got["outcome_flips"]["successes"], got["outcome_flips"]["n"]) == (2, 3)
    assert got["outcome_moves"] == {"ESCALATE -> AUTO_APPROVE": 1,
                                    "ESCALATE -> INSUFFICIENT_DOCUMENTATION": 1}  # fmt: skip
    assert (got["approvals_gained"], got["approvals_lost"]) == (1, 0)
    assert (got["status_flips"]["successes"], got["status_flips"]["n"]) == (2, 6)
    assert got["status_flips_by_criterion"] == {"C2.conservative": 1, "C4.rf_trauma": 1}
    with pytest.raises(ValueError, match="no decision"):
        rp._flips(base, {"a": arm["a"]}, ["a", "b"])


def _write_run(folder: Path, config: dict, cached=()) -> Path:
    folder.mkdir(parents=True)
    (folder / "config.json").write_text(json.dumps(config), encoding="utf-8")
    (folder / "decisions.jsonl").write_text(_decision(CID, "ESCALATE").model_dump_json() + "\n",
                                            encoding="utf-8")  # fmt: skip
    trace = {"case_id": CID, "cached": list(cached)}
    (folder / "trace.jsonl").write_text(json.dumps(trace) + "\n", encoding="utf-8")
    return folder


def _configs(tmp_path, validation, gold, system="b0"):
    tree = rp.TREE
    inputs = {runner._portable(tree): _sha(tree), runner._portable(validation): _sha(validation),
              runner._portable(gold): _sha(gold), RULES: "r"}  # fmt: skip
    base = {"name": "logged", "system": system, "git_dirty": False, "tree_sha256": "t",
            "models": {}, "prompt_versions": {}, "red_flags": ["C4.rf_trauma"], "unblinded": [],
            "pools": ["gold"], "inputs": inputs}  # fmt: skip
    cases, labels = rp.sources(validation, {"gold": gold}, validation)
    case_text, label_texts, _ = rp.build("typos-v1", cases, labels)
    key = ".cache/probes/typos-v1/"
    arm = {**base, "name": "arm",
           "inputs": {runner._portable(tree): _sha(tree), RULES: "r",
                      key + "validation.jsonl": rp._sha(case_text),
                      key + "gold.jsonl": rp._sha(label_texts["gold"])}}  # fmt: skip
    return base, arm


def _resample(base):
    return {**base, "name": "arm"}


@pytest.mark.parametrize("change, match", [
    (lambda b, a: a.update(system="b1"), r"differs from the logged run in \['system'\]"),
    (lambda b, a: a["inputs"].update({RULES: "other"}), "didn't run on the logged run's"),
    (lambda b, a: a["inputs"].update({".cache/probes/typos-v1/validation.jsonl": "0"}),
     "aren't the files `make` writes"),
    (lambda b, a: a.update(git_dirty=True), "dirty tree"),
    (lambda b, a: b["inputs"].update({next(k for k in b["inputs"] if "validation" in k): "0"}),
     "didn't run on today's validation cases"),
])  # fmt: skip
def test_compare_refuses_an_arm_that_isnt_the_logged_run_perturbed(tmp_path, change, match):
    validation, gold = _sources(tmp_path)
    base, arm = _configs(tmp_path, validation, gold)
    change(base, arm)
    logged = _write_run(tmp_path / "logged", base)
    probe = _write_run(tmp_path / "arm", arm)
    with pytest.raises((ValueError, PermissionError), match=match):
        rp.compare(logged, [probe], "x", out_root=tmp_path / "out", validation=validation,
                   label_files={"gold": gold})  # fmt: skip
    assert not (tmp_path / "out").exists()


def test_a_resample_arm_must_make_every_extraction_call_fresh(tmp_path):
    validation, gold = _sources(tmp_path)
    base, _ = _configs(tmp_path, validation, gold, system="pipeline")
    logged = _write_run(tmp_path / "logged", base, cached=[True, True, True])
    arm = _write_run(tmp_path / "arm", _resample(base), cached=[False, True, False])
    with pytest.raises(ValueError, match="makes every extraction call fresh"):
        rp.compare(logged, [arm], "x", out_root=tmp_path / "out", validation=validation,
                   label_files={"gold": gold})  # fmt: skip
    assert rp._which(_resample(base), validation) == rp.RESAMPLE
    assert rp._calls([{"cached": [False, True, False]}]) == {"calls": 3, "cached": 1, "made": 2}
