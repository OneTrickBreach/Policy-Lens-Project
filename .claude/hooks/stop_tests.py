"""Stop hook: run the fast tests before Claude ends a turn that changed Python (PLAN.md §15).

Skips when `stop_hook_active` is set (Claude is already continuing because of this hook) or
when no .py file differs from HEAD. Otherwise runs `pytest -q -m "not slow"`; a failure
exits 2, which shows the tail of the output to Claude and keeps it working.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def changed_python(cwd: Path) -> bool:
    try:
        r = subprocess.run(
            ["git", "status", "--porcelain"], cwd=cwd, capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(line.rstrip().endswith((".py", ".pyi")) for line in r.stdout.splitlines())


def main() -> int:
    payload = json.loads(sys.stdin.read())
    if payload.get("stop_hook_active"):
        return 0
    if not changed_python(ROOT):
        return 0
    try:
        r = subprocess.run(
            ["uv", "run", "--no-sync", "--quiet", "pytest", "-q", "-m", "not slow"],
            cwd=ROOT, capture_output=True, text=True, timeout=280,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"stop_tests could not run pytest ({type(e).__name__}).", file=sys.stderr)
        return 0
    if r.returncode not in (0, 5):  # 5: no tests collected
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-40:])
        print(f"Fast tests fail; fix them before stopping:\n{tail}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
