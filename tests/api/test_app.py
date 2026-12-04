"""A10.1: the service serves one logged run, read-only, as Decisions and PAS-shaped responses,
and refuses any run it can't serve safely: a holdout read, a holdout path or case, changed case
files, or decisions that don't match the run's cases (D-008, D-016, D-059)."""

import hashlib
import json
import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from policylens import decide
from policylens.api import app as api
from policylens.api import overrides as ov
from policylens.api import pas, report
from policylens.schemas import MissingItem, PARequest
from tests.schemas import factories as f

CASES = "data/cases/dev/validation.jsonl"
TREE = "data/criteria/criteria_tree.v1.json"
OUTCOMES = {"lbp-a": "AUTO_APPROVE", "lbp-b": "ESCALATE", "lbp-c": "INSUFFICIENT_DOCUMENTATION"}
MISSING = MissingItem(criterion_id="C8.signed_order", description="The signed, dated order.")
TREE_SHA = decide.tree_sha256(f.tree())


def _case(case_id: str, pool: str = "silver", split: str = "dev") -> PARequest:
    return PARequest(case_id=case_id, patient_id=f"p-{case_id}", pool=pool, split=split,
                     procedure="lumbar_spine_mri", requested_on=date(2026, 10, 1),
                     documents=[f.note_doc(case_id)], generator={"model": "test"})  # fmt: skip


def _decision(case_id: str, outcome: str):
    """A decision on f.tree()'s two leaves, under that tree, quoting the case's own note."""
    missing = [MISSING] if outcome == "INSUFFICIENT_DOCUMENTATION" else None
    quote = f.evidence().model_copy(update={"span": f.note_doc(case_id).span(0, 48)})
    results = [f.result("NOT_DOCUMENTED", ev=[], cid="C1.red_flag"), f.result(ev=[quote])]
    d = f.decision(outcome, results=results, missing=missing)
    provenance = d.provenance.model_copy(update={"tree_sha256": TREE_SHA})
    return d.model_copy(update={"case_id": case_id, "provenance": provenance})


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
           "git_sha": "61f5210", "tree_version": "v1", "tree_sha256": TREE_SHA,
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
    assert health["stage2_mode"] == "not recorded"  # the factory's decisions record no mode
    listed = client.get("/cases").json()
    assert [(c["case_id"], c["outcome"]) for c in listed] == sorted(OUTCOMES.items())
    for case_id, outcome in OUTCOMES.items():
        decision = client.get(f"/cases/{case_id}/decision").json()
        assert decision == _decision(case_id, outcome).model_dump(mode="json")
        response = client.get(f"/cases/{case_id}/claim-response").json()
        assert response["identifier"][0]["value"] == case_id
        assert _review_action(response) == ("A1" if outcome == "AUTO_APPROVE" else "A4")
        assert response["processNote"][0]["text"] == pas.NOTICE


def test_an_advisory_run_says_so_on_health_and_the_index(tmp_path):
    """D-064: auto-approval is off, and the served run's decisions record stage 2 advisory."""
    client = _client(tmp_path, cases=[_case("lbp-b"), _case("lbp-c")],
                     decisions=[_advisory("lbp-b", "ESCALATE"),
                                _advisory("lbp-c", "INSUFFICIENT_DOCUMENTATION")])  # fmt: skip
    assert client.get("/health").json()["stage2_mode"] == "advisory"
    index = client.get("/").text
    assert report.NOT_AUTOMATIC in index and "<th>stage 2</th><td>advisory</td>" in index


def _advisory(case_id: str, outcome: str):
    d = _decision(case_id, outcome)
    versions = d.provenance.prompt_versions | {"stage2_mode": "advisory"}
    return d.model_copy(update={"provenance": d.provenance.model_copy(
        update={"prompt_versions": versions})})  # fmt: skip


@pytest.mark.parametrize("advisory", [True, False])
def test_a_live_decision_takes_the_served_runs_stage_2_mode(tmp_path, monkeypatch, advisory):
    """On an advisory run (D-064) the gated pipeline's would-be approval is made advisory, as
    read 2 makes it, so a live case can't auto-approve; on any other run it is as decided."""
    from policylens.eval import runner

    class Gated:  # the pipeline gates (D-056) and would approve
        threshold = 0.3161

        def decide_case(self, case, tree, *, red_flags, commit):
            return types.SimpleNamespace(decision=_decision(case.case_id, "AUTO_APPROVE"))

    monkeypatch.setattr(runner, "default_pipeline", lambda inputs: Gated())
    monkeypatch.setattr(runner, "check_frozen", lambda tree, flags, frozen: None)
    decisions = ([_advisory(k, "ESCALATE") for k in OUTCOMES] if advisory
                 else [_decision(k, o) for k, o in OUTCOMES.items()])  # fmt: skip
    run, root = _run(tmp_path, decisions=decisions)
    served = api.load_run(run, root)
    client = TestClient(api.create_app(served, api.live_decider(served)))
    response = client.post("/cases/lbp-a/decide")
    assert response.status_code == 200
    live = response.json()["decision"]
    if advisory:
        assert live["outcome"] != "AUTO_APPROVE"
        assert live["provenance"]["prompt_versions"]["stage2_mode"] == "advisory"
    else:
        assert live["outcome"] == "AUTO_APPROVE"
        assert "stage2_mode" not in live["provenance"]["prompt_versions"]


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


def test_the_recorded_tree_must_be_the_one_the_decisions_name(tmp_path):
    # Decisions and config agree on a tree, but the tree file the run recorded is another one:
    # the review pages would show the wrong rules, so the run isn't served.
    other = "c" * 64
    decisions = [_decision(k, o) for k, o in OUTCOMES.items()]
    decisions = [d.model_copy(update={"provenance": d.provenance.model_copy(
        update={"tree_sha256": other})}) for d in decisions]  # fmt: skip
    run, root = _run(tmp_path, decisions=decisions, config={"tree_sha256": other})
    with pytest.raises(api.RunRefused, match="isn't the tree the run's decisions were made under"):
        api.load_run(run, root)


# --- A11.1: the review pages and the override log ------------------------------------------


def _review(tmp_path, **kw):
    """A client on a fresh run with its review log in tmp_path, and that log."""
    run, root = _run(tmp_path, **kw)
    served = api.load_run(run, root)
    log = api.override_log(served, tmp_path / "log" / "overrides.jsonl")
    return TestClient(api.create_app(served, log=log), follow_redirects=False), log


OVERRIDE = {"criterion_id": "C2.conservative", "status": "NOT_DOCUMENTED",
            "reason": "The PT note gives no dates, so four weeks isn't shown."}  # fmt: skip


def test_the_index_lists_every_case_and_says_how_to_review(tmp_path):
    client, _ = _review(tmp_path)
    page = client.get("/").text
    assert "How to review a case" in page and pas.NOTICE in page
    for case_id in OUTCOMES:
        assert f'<a href="/cases/{case_id}">{case_id}</a>' in page
    assert "wireframe" not in page.lower()


def test_each_rule_has_a_live_override_without_its_own_status(tmp_path):
    client, _ = _review(tmp_path)
    page = client.get("/cases/lbp-a").text
    forms = page.split('<form class="override" method="post" action="/cases/lbp-a/overrides">')
    assert len(forms) == 1 + len(f.tree().leaves())
    met = forms[2].split("</form>")[0]  # C2.conservative, which the system found MET
    assert 'value="C2.conservative"' in met and 'value="MET"' not in met
    assert 'value="NOT_MET"' in met and "required" in met


def test_an_override_is_logged_and_shown_on_every_page(tmp_path):
    client, log = _review(tmp_path)
    r = client.post("/cases/lbp-a/overrides", data=OVERRIDE)
    assert r.status_code == 303 and r.headers["location"] == "/cases/lbp-a#C2.conservative"
    [o] = log.read()
    assert (o.case_id, o.criterion_id, o.system_status, o.reviewer_status) == (
        "lbp-a", "C2.conservative", "MET", "NOT_DOCUMENTED")  # fmt: skip
    assert (o.run, o.tree_sha256, o.decision_git_sha) == ("pipeline-test", TREE_SHA, "61f5210")
    assert "reviewer" not in o.model_dump() and "outcome" not in o.model_dump()  # D-001
    case = client.get("/cases/lbp-a").text
    shown = report.esc(OVERRIDE["reason"])
    assert "Reviewer: Not documented" in case and shown in case
    assert shown in client.get("/log").text and ">1</td>" in client.get("/").text
    assert client.get("/overrides").json() == [o.model_dump(mode="json")]
    assert client.get("/cases/lbp-a/decision").json()["outcome"] == "AUTO_APPROVE"  # unchanged


def test_an_override_sent_as_json_answers_with_what_was_logged(tmp_path):
    client, log = _review(tmp_path)
    r = client.post("/cases/lbp-b/overrides", json=OVERRIDE)
    assert r.status_code == 201 and r.json() == log.read()[0].model_dump(mode="json")


@pytest.mark.parametrize(
    ("body", "match"),
    [
        ({**OVERRIDE, "criterion_id": "C9.none"}, "has no criterion"),
        ({**OVERRIDE, "status": "DENIED"}, "isn't one of"),  # there is no denial (D-001)
        ({**OVERRIDE, "status": "MET"}, "is MET already"),
        ({**OVERRIDE, "reason": "   "}, "needs a reason"),
        ({**OVERRIDE, "reason": "x" * 1001}, "the most is 1000"),
    ],
)  # fmt: skip
def test_an_override_that_cant_be_logged_is_refused_and_nothing_is_written(tmp_path, body, match):
    client, log = _review(tmp_path)
    r = client.post("/cases/lbp-a/overrides", json=body)
    assert r.status_code == 422 and match in r.json()["detail"]
    page = client.post("/cases/lbp-a/overrides", data=body)
    assert page.status_code == 422 and "Override not logged" in page.text
    assert log.read() == [] and not log.path.exists()


def test_malformed_overrides_are_refused(tmp_path):
    client, log = _review(tmp_path)
    assert client.post("/cases/lbp-z/overrides", json=OVERRIDE).status_code == 404
    assert client.post("/cases/lbp-a/overrides", content=b"x",
                       headers={"content-type": "text/plain"}).status_code == 415  # fmt: skip
    assert client.post("/cases/lbp-a/overrides", json=["C2"]).status_code == 422
    assert client.post("/cases/lbp-a/overrides", json={**OVERRIDE, "status": 3}).status_code == 422
    big = {**OVERRIDE, "reason": "x" * api.OVERRIDE_BODY_MAX}
    assert client.post("/cases/lbp-a/overrides", json=big).status_code == 413
    assert log.read() == []


def test_a_reason_is_shown_as_text_never_as_markup(tmp_path):
    client, _ = _review(tmp_path)
    client.post("/cases/lbp-a/overrides", data={**OVERRIDE, "reason": "<script>x()</script>"})
    for path in ("/cases/lbp-a", "/log"):
        page = client.get(path).text
        assert "<script>" not in page and "&lt;script&gt;x()&lt;/script&gt;" in page


def test_overrides_logged_at_once_are_all_kept(tmp_path):
    client, log = _review(tmp_path)
    reasons = [f"reason {i}" for i in range(8)]
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda x: client.post("/cases/lbp-c/overrides",
                                                    json={**OVERRIDE, "reason": x}).status_code,
                              reasons))  # fmt: skip
    assert codes == [201] * 8 and sorted(o.reason for o in log.read()) == reasons


def test_the_log_shows_only_the_served_runs_overrides(tmp_path):
    client, log = _review(tmp_path)
    client.post("/cases/lbp-a/overrides", json=OVERRIDE)
    other = log.read()[0].model_copy(update={"run": "pipeline-older"})
    log.append(other)
    assert len(log.read()) == 2 and len(client.get("/overrides").json()) == 1


def test_the_review_log_is_never_kept_with_the_runs_or_the_data(tmp_path, monkeypatch):
    run, root = _run(tmp_path)
    served = api.load_run(run, root)
    for path in (run / "overrides.jsonl", root / "evals" / "overrides.jsonl",
                 root / "data" / "overrides.jsonl"):  # fmt: skip
        with pytest.raises(api.RunRefused, match="never kept with the runs or the data"):
            api.override_log(served, path)
    with pytest.raises(api.RunRefused, match="D-008"):
        api.override_log(served, root / ("data/cases/" + "holdout" + "/overrides.jsonl"))
    assert (
        api.override_log(served).path == (root / ".cache/overrides/pipeline-test.jsonl").resolve()
    )
    monkeypatch.setenv("POLICYLENS_OVERRIDE_LOG", str(tmp_path / "share" / "log.jsonl"))
    assert api.override_log(served).path == (tmp_path / "share" / "log.jsonl").resolve()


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


# --- A11.2: the review log's guards for the public deployment (#69's review) ---------------


def test_a_body_past_the_cap_is_refused_before_it_is_read(tmp_path):
    client, log = _review(tmp_path)
    url, kind = "/cases/lbp-a/overrides", {"content-type": "application/json"}
    small = json.dumps(OVERRIDE).encode()
    declared = client.post(
        url, content=small, headers={**kind, "content-length": str(api.OVERRIDE_BODY_MAX + 1)}
    )
    assert declared.status_code == 413  # by its Content-Length alone
    assert client.post(url, content=small, headers={**kind, "content-length": "lots"}
                       ).status_code == 400  # fmt: skip
    chunks = (b"x" * 4096 for _ in range(8))  # no Content-Length: refused while it is read
    assert client.post(url, content=chunks, headers=kind).status_code == 413
    assert client.post(url, content=small, headers=kind).status_code == 201  # under the cap
    assert len(log.read()) == 1


def test_the_append_runs_off_the_event_loop(tmp_path, monkeypatch):
    ran = []

    async def threadpool(fn, *args):
        ran.append(fn.__name__)
        return fn(*args)

    monkeypatch.setattr(api, "run_in_threadpool", threadpool)
    client, log = _review(tmp_path)
    assert client.post("/cases/lbp-a/overrides", json=OVERRIDE).status_code == 201
    assert ran == ["append"] and len(log.read()) == 1


def test_an_unreadable_log_line_is_reported_and_skipped(tmp_path):
    client, log = _review(tmp_path)
    client.post("/cases/lbp-a/overrides", json=OVERRIDE)
    with log.path.open("ab") as out:
        out.write(b'{"case_id": "lbp-a", "torn\n')  # line 2: a torn write
        out.write(b"\xff\xfe not text\n")  # line 3: not UTF-8
    client.post("/cases/lbp-b/overrides", json=OVERRIDE)
    scan = log.scan()
    assert [o.case_id for o in scan.overrides] == ["lbp-a", "lbp-b"] and scan.unreadable == [2, 3]
    page = client.get("/log").text
    assert "2 lines of the review log couldn't be read and aren't shown (lines 2, 3)" in page
    assert (
        client.get("/cases/lbp-a").status_code == 200 and len(client.get("/overrides").json()) == 2
    )


def test_a_torn_last_line_doesnt_swallow_the_next_override(tmp_path):
    client, log = _review(tmp_path)
    client.post("/cases/lbp-a/overrides", json=OVERRIDE)
    with log.path.open("ab") as out:
        out.write(b'{"case_id": "lbp-a"')  # the process died mid-line: no newline
    client.post("/cases/lbp-b/overrides", json=OVERRIDE)
    scan = log.scan()
    assert [o.case_id for o in scan.overrides] == ["lbp-a", "lbp-b"] and scan.unreadable == [2]


def test_a_full_log_refuses_new_overrides_and_keeps_the_old(tmp_path):
    run, root = _run(tmp_path)
    served = api.load_run(run, root)
    log = ov.OverrideLog(tmp_path / "log.jsonl")
    assert log.max_bytes == ov.LOG_MAX_BYTES
    client = TestClient(api.create_app(served, log=log), follow_redirects=False)
    assert client.post("/cases/lbp-a/overrides", json=OVERRIDE).status_code == 201
    size = log.path.stat().st_size
    log.max_bytes = size + 10  # no room for another
    full = client.post("/cases/lbp-b/overrides", json=OVERRIDE)
    assert full.status_code == 507 and "the review log is full" in full.json()["detail"]
    page = client.post("/cases/lbp-b/overrides", data=OVERRIDE)
    assert page.status_code == 507 and "Override not logged" in page.text
    assert log.path.stat().st_size == size and [o.case_id for o in log.read()] == ["lbp-a"]


def _fake_server(monkeypatch, served):
    """main() on `served`, with a stand-in for uvicorn that records where it would listen."""
    started = []
    monkeypatch.setattr(api, "load_run", lambda path: served)
    fake = types.SimpleNamespace(run=lambda app, host, port: started.append((host, port)))
    monkeypatch.setitem(sys.modules, "uvicorn", fake)
    return started


def test_main_checks_the_review_log_before_it_starts(tmp_path, monkeypatch, capsys):
    run, root = _run(tmp_path)
    started = _fake_server(monkeypatch, api.load_run(run, root))
    blocked = tmp_path / "a-folder.jsonl"
    blocked.mkdir()  # a log that can't be opened for appending
    assert api.main(["--run", "x", "--override-log", str(blocked)]) == 1
    assert "can't be written" in capsys.readouterr().err and started == []
    log = tmp_path / "share" / "log.jsonl"  # created by the check
    assert api.main(["--run", "x", "--override-log", str(log)]) == 0
    assert log.is_file() and started == [("127.0.0.1", 8000)]
    with log.open("ab") as out:
        out.write(b"not json\n")
    assert api.main(["--run", "x", "--override-log", str(log), "--host", "0.0.0.0"]) == 0
    assert "1 lines of the review log can't be read and are skipped (lines 1)" in (
        capsys.readouterr().err)  # fmt: skip


def test_main_takes_the_run_from_the_environment(tmp_path, monkeypatch, capsys):
    read = tmp_path / "2026-11-20-read-2"  # refused by its name, so no server starts
    read.mkdir()
    monkeypatch.setenv(api.RUN_ENV, str(read))
    assert api.main([]) == 1 and "holdout read" in capsys.readouterr().err
