"""A10.1: the service serves one logged run, read-only, as Decisions and PAS-shaped responses,
and refuses any run it can't serve safely: a holdout read, a holdout path or case, changed case
files, or decisions that don't match the run's cases (D-008, D-016, D-059)."""

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from policylens.api import app as api
from policylens.api import pas
from policylens.schemas import MissingItem, PARequest
from tests.schemas import factories as f

CASES = "data/cases/dev/validation.jsonl"
TREE = "data/criteria/criteria_tree.v1.json"
OUTCOMES = {"lbp-a": "AUTO_APPROVE", "lbp-b": "ESCALATE", "lbp-c": "INSUFFICIENT_DOCUMENTATION"}
MISSING = MissingItem(criterion_id="C8.signed_order", description="The signed, dated order.")


def _case(case_id: str, pool: str = "silver", split: str = "dev") -> PARequest:
    return PARequest(case_id=case_id, patient_id=f"p-{case_id}", pool=pool, split=split,
                     procedure="lumbar_spine_mri", requested_on=date(2026, 10, 1),
                     documents=[f.note_doc(case_id)], generator={"model": "test"})  # fmt: skip


def _decision(case_id: str, outcome: str):
    missing = [MISSING] if outcome == "INSUFFICIENT_DOCUMENTATION" else None
    return f.decision(outcome, missing=missing).model_copy(update={"case_id": case_id})


def _sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run(tmp_path, *, cases=None, decisions=None, config=None, name="2026-11-19-pipeline-test"):
    """A logged run as the runner writes it, under a repo root of its own: its case file, its
    tree file, config.json and decisions.jsonl. Returns (run folder, repo root)."""
    root = tmp_path / "repo"
    cases = [_case(k) for k in OUTCOMES] if cases is None else cases
    decisions = [_decision(k, o) for k, o in OUTCOMES.items()] if decisions is None else decisions
    case_file, tree_file = root / CASES, root / TREE
    case_file.parent.mkdir(parents=True)
    tree_file.parent.mkdir(parents=True)
    case_file.write_text("".join(c.model_dump_json() + "\n" for c in cases), encoding="utf-8")
    tree_file.write_text(f.tree().model_dump_json(), encoding="utf-8")
    run = root / "evals" / "results" / name
    run.mkdir(parents=True)
    cfg = {"system": "pipeline", "name": name.split("-", 3)[-1], "created_at": "2026-11-19T00:00",
           "git_sha": "61f5210", "tree_version": "v1", "tree_sha256": "a" * 64,
           "red_flags": [], "inputs": {TREE: _sha(tree_file), CASES: _sha(case_file)},
           "cases": len(decisions), "pools": ["silver"]}  # fmt: skip
    cfg.update(config or {})
    (run / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    (run / "decisions.jsonl").write_text("".join(d.model_dump_json() + "\n" for d in decisions),
                                         encoding="utf-8")  # fmt: skip
    return run, root


def _client(tmp_path, decider=None, **kw) -> TestClient:
    run, root = _run(tmp_path, **kw)
    return TestClient(api.create_app(api.load_run(run, root), decider))


def _review_action(response: dict) -> str:
    review = response["item"][0]["adjudication"][0]["extension"][0]["extension"][0]
    return review["valueCodeableConcept"]["coding"][0]["code"]


def test_the_service_serves_each_case_as_its_decision_and_a_pas_response(tmp_path):
    client = _client(tmp_path)
    health = client.get("/health").json()
    assert health["cases"] == 3 and health["live"] is False and health["notice"] == pas.NOTICE
    listed = client.get("/cases").json()
    assert [(c["case_id"], c["outcome"]) for c in listed] == sorted(OUTCOMES.items())
    for case_id, outcome in OUTCOMES.items():
        decision = client.get(f"/cases/{case_id}/decision").json()
        assert decision == _decision(case_id, outcome).model_dump(mode="json")
        response = client.get(f"/cases/{case_id}/claim-response").json()
        assert response["identifier"][0]["value"] == case_id
        assert _review_action(response) == ("A1" if outcome == "AUTO_APPROVE" else "A4")
        assert response["processNote"][0]["text"] == pas.NOTICE


def test_a_case_the_run_doesnt_hold_is_404(tmp_path):
    client = _client(tmp_path)
    for path in ("/cases/lbp-z/decision", "/cases/lbp-z/claim-response"):
        assert client.get(path).status_code == 404
    assert client.post("/cases/lbp-z/decide").status_code == 404


def test_a_live_decision_is_501_without_the_pipeline(tmp_path):
    response = _client(tmp_path).post("/cases/lbp-a/decide")
    assert response.status_code == 501 and "Track C" in response.json()["detail"]


def test_a_live_decision_is_the_pipelines_own_and_isnt_stored(tmp_path):
    def decider(case):
        return _decision(case.case_id, "ESCALATE")

    client = _client(tmp_path, decider=decider)
    assert client.get("/health").json()["live"] is True
    body = client.post("/cases/lbp-a/decide").json()
    assert body["decision"]["outcome"] == "ESCALATE"
    assert _review_action(body["claim_response"]) == "A4"
    assert client.get("/cases/lbp-a/decision").json()["outcome"] == "AUTO_APPROVE"  # the run's
    wrong = _client(tmp_path / "w", decider=lambda c: _decision("lbp-b", "ESCALATE"))
    assert wrong.post("/cases/lbp-a/decide").status_code == 500


def _provenance(**update):
    p = _decision("lbp-a", "ESCALATE").provenance
    return p.model_copy(update=update)


def test_the_pipeline_differences_are_its_tree_models_and_prompts_not_its_commit_or_time():
    logged = _provenance()
    later = _provenance(git_sha="81a6b7a", created_at=datetime(2026, 11, 19, 18, 0))
    assert api.pipeline_differences(logged, later) == []
    newer = _provenance(tree_sha256="b" * 64, models={"extraction": "nvidia/nemotron",
                                                      "stage2": "verifier"},
                        prompt_versions={"extraction": "v2"})  # fmt: skip
    assert api.pipeline_differences(logged, newer) == [
        "tree_sha256", "models.stage2", "prompt_versions.extraction"]  # fmt: skip


def test_live_decisions_turn_off_at_the_first_from_another_pipeline(tmp_path):
    calls = []

    def older_run(case):  # today's pipeline, serving a run logged with an earlier prompt
        calls.append(case.case_id)
        d = _decision(case.case_id, "ESCALATE")
        return d.model_copy(
            update={"provenance": _provenance(prompt_versions={"extraction": "v2"})}
        )

    client = _client(tmp_path, decider=older_run)
    first = client.post("/cases/lbp-a/decide")
    assert first.status_code == 409 and "prompt_versions.extraction" in first.json()["detail"]
    assert client.post("/cases/lbp-b/decide").status_code == 409
    assert calls == ["lbp-a"]  # the second wasn't decided at all
    assert client.get("/health").json()["live"] is False
    assert client.get("/cases/lbp-a/decision").json()["outcome"] == "AUTO_APPROVE"  # still served


def test_live_decisions_run_one_at_a_time(tmp_path):
    active, most, lock = [0], [0], threading.Lock()

    def slow(case):
        with lock:
            active[0] += 1
            most[0] = max(most[0], active[0])
        time.sleep(0.05)
        with lock:
            active[0] -= 1
        return _decision(case.case_id, "ESCALATE")

    client = _client(tmp_path, decider=slow)
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda k: client.post(f"/cases/{k}/decide").status_code,
                              ["lbp-a", "lbp-b", "lbp-c", "lbp-a"]))  # fmt: skip
    assert codes == [200] * 4 and most[0] == 1


def test_a_holdout_read_is_refused_by_its_folder_before_anything_in_it_is_opened(tmp_path):
    read = tmp_path / "2026-11-08-read-1"
    read.mkdir()  # empty: opening its config would fail with another error
    with pytest.raises(api.RunRefused, match="holdout read"):
        api.load_run(read, tmp_path)


@pytest.mark.parametrize("key", api.READ_KEYS)
def test_a_holdout_reads_config_is_refused_whatever_the_folder_is_called(tmp_path, key):
    run, root = _run(tmp_path, config={key: "read-2"})
    with pytest.raises(api.RunRefused, match="holdout read"):
        api.load_run(run, root)


def test_a_holdout_path_is_refused_before_it_is_opened(tmp_path):
    guarded = "data/cases/" + "holdout" + "/cases.jsonl"  # never created, never opened
    run, root = _run(tmp_path, config={"inputs": {guarded: "0" * 64}})
    with pytest.raises(api.RunRefused, match="D-008"):
        api.load_run(run, root)


def test_a_holdout_case_is_refused(tmp_path):
    run, root = _run(tmp_path, cases=[_case("lbp-a", split="holdout"), _case("lbp-b"),
                                      _case("lbp-c")])  # fmt: skip
    with pytest.raises(api.RunRefused, match="holdout case"):
        api.load_run(run, root)


def test_a_case_file_changed_since_the_run_is_refused(tmp_path):
    run, root = _run(tmp_path)
    with (root / CASES).open("a", encoding="utf-8") as out:
        out.write(_case("lbp-d").model_dump_json() + "\n")
    with pytest.raises(api.RunRefused, match="changed since the run"):
        api.load_run(run, root)


@pytest.mark.parametrize(
    ("decisions", "match"),
    [
        ([_decision("lbp-a", "ESCALATE"), _decision("lbp-b", "ESCALATE"),
          _decision("lbp-z", "ESCALATE")], "isn't among the run's cases"),
        ([_decision("lbp-a", "ESCALATE"), _decision("lbp-a", "ESCALATE"),
          _decision("lbp-b", "ESCALATE")], "two decisions"),
        ([_decision("lbp-a", "ESCALATE"), _decision("lbp-b", "ESCALATE")], "have no decision"),
    ],
)  # fmt: skip
def test_the_decisions_must_be_one_for_each_of_the_runs_cases(tmp_path, decisions, match):
    run, root = _run(tmp_path, decisions=decisions)
    with pytest.raises(api.RunRefused, match=match):
        api.load_run(run, root)


def test_a_decision_under_another_tree_is_refused(tmp_path):
    run, root = _run(tmp_path, config={"tree_sha256": "b" * 64})
    with pytest.raises(api.RunRefused, match="another tree"):
        api.load_run(run, root)


def test_only_the_runs_pools_are_served(tmp_path):
    cases = [_case("lbp-a"), _case("lbp-b"), _case("lbp-c"), _case("lbp-g", pool="gold")]
    client = _client(tmp_path, cases=cases)
    assert [c["case_id"] for c in client.get("/cases").json()] == sorted(OUTCOMES)
    assert client.get("/cases/lbp-g/decision").status_code == 404


def test_a_folder_that_decided_nothing_is_refused(tmp_path):
    run, root = _run(tmp_path)
    (run / "decisions.jsonl").unlink()
    with pytest.raises(api.RunRefused, match="decided no case"):
        api.load_run(run, root)


@pytest.mark.parametrize("config", [{"system": "b0"}, {"plugin": {"hook": "scorer"}}])
def test_live_runs_policylens_only(tmp_path, config):
    run, root = _run(tmp_path, config=config)
    with pytest.raises(api.RunRefused, match="--live runs PolicyLens"):
        api.live_decider(api.load_run(run, root))


def test_main_refuses_a_run_it_cant_serve_without_starting_a_server(tmp_path, capsys):
    read = tmp_path / "2026-11-20-read-2"
    read.mkdir()
    assert api.main(["--run", str(read)]) == 1
    assert "REFUSED" in capsys.readouterr().err
