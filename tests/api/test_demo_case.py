"""A13.1: scripts/demo_case.py shows the dev case the originator names on the day, from the
frozen system's logged runs or live, always as stage 2 advisory (D-064), from dev files only."""

import importlib.util
import json

import pytest

from policylens.api import report
from policylens.config import REPO_ROOT
from tests.api.test_app import TREE, _case, _decision, _run


def _script():
    path = REPO_ROOT / "scripts" / "demo_case.py"
    spec = importlib.util.spec_from_file_location("demo_case", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


demo = _script()


def _logged(tmp_path):
    """A gated logged run (the fixture's decisions record no stage-2 mode), and a finder on it."""
    run, root = _run(tmp_path)
    return run, root, lambda cid: demo.logged(cid, runs=(run.name,), results=run.parent, root=root)


def test_a_logged_case_is_shown_advisory_from_the_files_its_run_recorded(tmp_path, capsys):
    run, root, find = _logged(tmp_path)
    opened = []
    assert demo.main(["lbp-a"], find=find, out_dir=tmp_path / "out", open_page=opened.append) == 0
    page = (tmp_path / "out" / "lbp-a.html").read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert f"lbp-a: logged in {run.name}" in out and "stage 2 advisory" in out
    assert "(AUTO_APPROVE)" not in out  # the gated run approved it; advisory doesn't
    assert report.NOT_AUTOMATIC in page and opened == [(tmp_path / "out" / "lbp-a.html").as_uri()]
    found = find("lbp-a")
    assert found.case == _case("lbp-a") and found.decision.outcome == "AUTO_APPROVE"
    assert demo.advisory(found.decision, found.tree, ()).outcome != "AUTO_APPROVE"


def test_a_case_no_logged_run_decided_needs_live(tmp_path, capsys):
    _, root, find = _logged(tmp_path)
    assert demo.main(["lbp-z", "--no-open"], find=find, out_dir=tmp_path / "out") == 1
    assert "needs --live" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()

    flags = tmp_path / "red_flags.json"
    flags.write_text(json.dumps({"tree_version": "v1", "red_flags": []}), encoding="utf-8")
    live = demo.advisory(_decision("lbp-z", "ESCALATE"), find("lbp-a").tree, ())
    assert demo.main(["lbp-z", "--live", "--no-open"], find=find, find_dev=_case,
                     decider=lambda case: live, out_dir=tmp_path / "out",
                     tree_file=root / TREE, red_flags_file=flags) == 0  # fmt: skip
    assert "no logged run decided it" in capsys.readouterr().out
    assert report.NOT_AUTOMATIC in (tmp_path / "out" / "lbp-z.html").read_text(encoding="utf-8")


def test_live_on_a_logged_case_says_whether_it_matches(tmp_path, capsys):
    _, _, find = _logged(tmp_path)
    found = find("lbp-b")
    same = demo.advisory(found.decision, found.tree, ())
    assert demo.main(["lbp-b", "--live", "--no-open"], find=find, decider=lambda case: same,
                     out_dir=tmp_path / "out") == 0  # fmt: skip
    assert "Live: the same as logged." in capsys.readouterr().out
    first = same.criterion_results[0]
    moved = first.model_copy(update={"status": "NEEDS_JUDGMENT" if first.status != "NEEDS_JUDGMENT"
                                     else "NOT_DOCUMENTED"})  # fmt: skip
    other = same.model_copy(update={"criterion_results": [moved, *same.criterion_results[1:]]})
    demo.main(["lbp-b", "--live", "--no-open"], find=find, decider=lambda case: other,
              out_dir=tmp_path / "out")  # fmt: skip
    assert "differs from the logged decision in 1:" in capsys.readouterr().out


def test_dev_files_only(tmp_path):
    with pytest.raises(PermissionError):
        demo.dev_case("lbp-a", cases_dir=tmp_path / "holdout")  # refused before it is opened
    with pytest.raises(PermissionError):
        demo.logged("lbp-a", runs=("2026-12-05-read-2",), results=tmp_path / "holdout")


def test_the_logged_runs_are_the_frozen_pipelines_on_the_dev_pool():
    for name in demo.LOGGED:
        config = json.loads((demo.RESULTS / name / "config.json").read_text(encoding="utf-8"))
        assert config["system"] == "pipeline" and not config["git_dirty"]
        assert all(n.startswith(("data/cases/dev/", "data/criteria/", "data/gold/"))
                   for n in config["inputs"])  # fmt: skip
