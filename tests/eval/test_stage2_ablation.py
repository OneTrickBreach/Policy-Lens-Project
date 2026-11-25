"""C11.1's stage-2 ablation (eval/stage2_ablation.py) on the fixture cases: the gate arm is the
plain pipeline, the advisory arm approves nothing, the off arm counts every verified quote, and
the run-time wrapping is always undone."""

import json

import pytest

from policylens import pipeline as pl
from policylens.eval import runner
from policylens.eval import stage2_ablation as ab
from policylens.schemas import Evidence
from policylens.verify import support
from tests.eval.test_runner import NOW, PerCase, inputs
from tests.fixtures import pipeline as fx
from tests.test_pipeline import pipeline


def _run(files, tmp_path, name, pipe):
    return runner.run("pipeline", inputs(files), name=name, out_root=tmp_path / "runs",
                      commit="abc1234", now=NOW, pipeline=pipe)  # fmt: skip


def _decisions(folder):
    return {
        d["case_id"]: d
        for d in map(
            json.loads, (folder / "decisions.jsonl").read_text(encoding="utf-8").splitlines()
        )
    }


@pytest.fixture
def ran(tmp_path):
    files = fx.write(tmp_path / "fixtures")
    base = pipeline(PerCase(), tmp_path / "embeddings")
    timer = ab.Timer()
    pipes = ab.arms(base.retriever, base.nli, client=base.client, timer=timer, threshold=0.0)
    out = {}
    for name in ab.ARMS:
        with ab.arm(name, timer):
            out[name] = _decisions(_run(files, tmp_path, name, pipes[name]))
    plain = _decisions(_run(files, tmp_path, "plain", pipeline(PerCase(), tmp_path / "e2")))
    return out, plain, timer


def test_the_gate_arm_is_the_plain_pipeline(ran):
    out, plain, _ = ran

    def strip(d):
        return d["outcome"], [(r["criterion_id"], r["status"]) for r in d["criterion_results"]]

    assert {k: strip(v) for k, v in out["gate"].items()} == {k: strip(v) for k, v in plain.items()}
    assert any(d["outcome"] == "AUTO_APPROVE" for d in plain.values())  # the fixtures approve


def test_the_advisory_arm_never_approves(ran):
    out, _, _ = ran
    assert not any(d["outcome"] == "AUTO_APPROVE" for d in out["advisory"].values())
    assert {
        d["provenance"]["prompt_versions"]["stage2_mode"] for d in out["advisory"].values()
    } == {"advisory"}


def test_the_off_arm_counts_every_verified_quote_except_the_onset_rule(ran):
    out, _, _ = ran
    seen = 0
    for d in out["off"].values():
        assert d["provenance"]["models"]["stage2"] == ab.OFF_NAME
        for r in d["criterion_results"]:
            for e in r["evidence"]:
                if e["span_verified"] and e["verifier"] != support.ONSET_CHECK:
                    assert (e["support_verdict"], e["support_score"], e["verifier"]) == (
                        "ENTAILED",
                        1.0,
                        ab.OFF_NAME,
                    )
                    seen += 1
    assert seen


def test_every_arm_is_timed_and_retrieval_runs_once_per_case(ran):
    _, _, timer = ran
    for name in ab.ARMS:
        t = ab.timing(timer, name)
        assert t["stage2"]["n"] == len(fx.cases()) and t["extraction"]["median"] is not None
        assert t["llm_calls"]["total"] > 0
    assert ab.timing(timer, "gate")["retrieval"]["median"] > 0
    assert ab.timing(timer, "advisory")["retrieval"]["median"] == 0  # memoized


def test_the_wrapping_is_undone_even_when_a_run_fails():
    before = (pl._stage_1, pl.verify_support)
    with pytest.raises(RuntimeError), ab.arm("off", ab.Timer()):
        assert pl.verify_support is not support.verify_support
        raise RuntimeError("a run failed")
    assert (pl._stage_1, pl.verify_support) == before
    with pytest.raises(ValueError, match="arm must be one of"), ab.arm("sideways", ab.Timer()):
        pass


def test_accepted_leaves_unverified_and_onset_spans_alone():
    span = fx.gold()[0].evidence[0].span
    raw = Evidence(criterion_id="C2", span=span, stance="SUPPORTS", span_verified=True,
                   support_verdict="NOT_ENTAILED", support_score=0.1, verifier="v")  # fmt: skip
    onset = raw.model_copy(update={"verifier": support.ONSET_CHECK})
    failed = raw.model_copy(update={"span_verified": False, "support_verdict": "UNCHECKED",
                                    "support_score": None, "verifier": None})  # fmt: skip
    assert ab._accepted(raw).support_verdict == "ENTAILED"
    assert ab._accepted(onset) is onset and ab._accepted(failed) is failed


def test_the_uncached_extraction_estimate_subtracts_the_measured_stages():
    timer = ab.Timer()
    timer.arm, timer.case = "gate", "c1"
    timer.add("retrieval", 1.0)
    timer.add("stage1", 0.5)
    timer.add("stage2", 0.5)
    trace = [{"case_id": "c1", "seconds": 12.0, "cached": [False, False, False]},
             {"case_id": "c2", "seconds": 9.0, "cached": [True, False, False]}]  # fmt: skip
    est = ab.uncached_extraction(trace, timer)
    assert est["cases_uncached"] == 1 and est["seconds"]["median"] == 10.0
