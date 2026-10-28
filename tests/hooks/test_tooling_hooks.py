"""ruff_post formats only Python files; stop_tests never loops and skips when nothing changed."""

from tests.hooks.conftest import run_hook


def post_edit(path, tool="Write"):
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": tool,
        "tool_input": {"file_path": str(path)},
    }
    return run_hook("ruff_post.py", payload)


def test_ruff_post_ignores_other_files(tmp_path):
    md = tmp_path / "notes.md"
    md.write_text("x  =  1\n")
    assert post_edit(md).returncode == 0
    assert md.read_text() == "x  =  1\n"


def test_ruff_post_formats_python_and_keeps_unused_imports(tmp_path):
    py = tmp_path / "mod.py"
    py.write_text("import os\nx  =  1\n")
    assert post_edit(py, tool="Edit").returncode == 0
    assert py.read_text() == "import os\n\nx = 1\n"


def test_ruff_post_reports_what_it_cannot_fix(tmp_path):
    py = tmp_path / "bad.py"
    py.write_text("def f():\n    return undefined_name\n")
    result = post_edit(py)
    assert result.returncode == 2
    assert "F821" in result.stderr


def test_stop_tests_respects_stop_hook_active():
    payload = {"hook_event_name": "Stop", "stop_hook_active": True}
    assert run_hook("stop_tests.py", payload).returncode == 0
