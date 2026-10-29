"""PostToolUse hook: format and lint each Python file Claude writes or edits (PLAN.md §15).

Runs `ruff format`, then `ruff check --fix`, on that one file. Unused imports and variables
(F401, F841) are left alone while Claude edits: an edit that adds an import before the code
that uses it would otherwise lose the import. `ruff check .` still catches them before a
commit. Lint errors that remain exit 2, which shows them to Claude; the edit itself stands.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # where uv finds ruff and the config
PROJECT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ROOT)  # the files it may touch


def ruff(*args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            ["uv", "run", "--no-sync", "--quiet", "ruff", *args],
            cwd=ROOT, capture_output=True, text=True, timeout=60,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None


def main() -> int:
    payload = json.loads(sys.stdin.read())
    path = (payload.get("tool_input") or {}).get("file_path") or ""
    if not path.endswith((".py", ".pyi")) or not Path(path).is_file():
        return 0
    if not Path(path).resolve().is_relative_to(PROJECT.resolve()):
        return 0  # outside the repo: not ours to format
    if ruff("format", path) is None:
        return 0  # no uv or ruff here; CI still checks
    result = ruff(
        "check", "--fix", "--extend-ignore", "F401,F841", "--output-format", "concise", path
    )  # fmt: skip
    if result is not None and result.returncode == 1:
        print(f"ruff found problems it could not fix:\n{result.stdout.strip()}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
