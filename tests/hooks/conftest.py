"""Replay Claude Code hook payloads through the hook scripts, as Claude Code runs them."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# POLICYLENS_HOOKS_DIR tests a draft copy before it replaces the live hooks: a broken live
# guard fails closed and blocks every tool call.
HOOKS = Path(os.environ.get("POLICYLENS_HOOKS_DIR") or ROOT / ".claude" / "hooks")


def run_hook(
    name: str, payload: dict, cwd: Path = ROOT, project: Path = ROOT
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOKS / name)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=cwd,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
        timeout=60,
    )


def pre_tool(tool_name: str, tool_input: dict, cwd: Path | str = ROOT) -> dict:
    return {
        "session_id": "test",
        "transcript_path": "",
        "cwd": str(cwd),
        "permission_mode": "default",
        "hook_event_name": "PreToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_use_id": "toolu_test",
    }


@pytest.fixture
def root() -> Path:
    return ROOT
