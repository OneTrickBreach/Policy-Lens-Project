"""ruff_post formats only Python files in the project; stop_tests never loops and notices
changed Python; settings.json runs every hook with a command that works."""

import importlib.util
import json
import os
import shlex
import subprocess

import pytest

from tests.hooks.conftest import HOOKS, ROOT, pre_tool, run_hook


def post_edit(path, project, tool="Write"):
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": tool,
        "tool_input": {"file_path": str(path)},
    }
    return run_hook("ruff_post.py", payload, project=project)


def test_ruff_post_ignores_other_files(tmp_path):
    md = tmp_path / "notes.md"
    md.write_text("x  =  1\n")
    assert post_edit(md, tmp_path).returncode == 0
    assert md.read_text() == "x  =  1\n"


def test_ruff_post_formats_python_and_keeps_unused_imports(tmp_path):
    py = tmp_path / "mod.py"
    py.write_text("import os\nx  =  1\n")
    assert post_edit(py, tmp_path, tool="Edit").returncode == 0
    assert py.read_text() == "import os\n\nx = 1\n"


def test_ruff_post_reports_what_it_cannot_fix(tmp_path):
    py = tmp_path / "bad.py"
    py.write_text("def f():\n    return undefined_name\n")
    result = post_edit(py, tmp_path)
    assert result.returncode == 2
    assert "F821" in result.stderr


def test_ruff_post_leaves_files_outside_the_project_alone(tmp_path):
    # review: it reformatted files anywhere with the repo's config.
    project, outside = tmp_path / "project", tmp_path / "elsewhere.py"
    project.mkdir()
    outside.write_text("x  =  1\n")
    assert post_edit(outside, project).returncode == 0
    assert outside.read_text() == "x  =  1\n"


def test_stop_tests_respects_stop_hook_active():
    payload = {"hook_event_name": "Stop", "stop_hook_active": True}
    assert run_hook("stop_tests.py", payload).returncode == 0


def test_stop_tests_notices_changed_python_only(tmp_path):
    spec = importlib.util.spec_from_file_location("stop_tests", HOOKS / "stop_tests.py")
    stop_tests = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stop_tests)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "notes.md").write_text("x\n")
    assert not stop_tests.changed_python(tmp_path)
    (tmp_path / "mod.py").write_text("x = 1\n")
    assert stop_tests.changed_python(tmp_path)


def settings_commands():
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    for event, groups in settings["hooks"].items():
        for group in groups:
            for hook in group["hooks"]:
                yield event, hook["command"]


@pytest.mark.parametrize(("event", "command"), list(settings_commands()))
def test_settings_run_each_hook_through_uv_as_claude_code_does(event, command):
    # Run the exact command from settings.json, not sys.executable (review).
    argv = shlex.split(command.replace("$CLAUDE_PROJECT_DIR", ROOT.as_posix()))
    assert argv[:4] == ["uv", "run", "--no-project", "--quiet"]
    payload = pre_tool("Bash", {"command": "echo ok"}) | {"hook_event_name": event}
    if event == "Stop":
        payload["stop_hook_active"] = True
    result = subprocess.run(
        argv,
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(ROOT)},
    )
    assert result.returncode == 0, result.stderr


def test_the_live_guard_blocks_through_uv_too():
    command = next(c for e, c in settings_commands() if "guard_holdout" in c)
    argv = shlex.split(command.replace("$CLAUDE_PROJECT_DIR", ROOT.as_posix()))
    payload = pre_tool("Read", {"file_path": str(ROOT / "data" / "gold" / ("hold" + "out.jsonl"))})
    result = subprocess.run(
        argv, input=json.dumps(payload), capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 2 and "Blocked by guard_holdout" in result.stderr
