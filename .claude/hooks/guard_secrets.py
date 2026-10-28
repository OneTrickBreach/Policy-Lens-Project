"""PreToolUse hook: no API key is ever written, echoed, read from .env, or committed.

Blocks (exit code 2) any of these (PLAN.md §15):
- a Write, Edit or NotebookEdit whose new text holds a key-shaped string;
- a Bash or PowerShell command that holds one, or that names .env other than to create it
  from .env.example or test that it exists;
- a `git commit` whose staged changes add one, or a `git push` whose unpushed commits do.

It reports where a key is and what kind, never the key. If the script fails, it blocks.
Stdlib only, so it runs before `uv sync`.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

import _shell  # sits next to this script

KEY_PATTERNS = (
    ("an OpenRouter key", r"sk-or-v1-[0-9a-f]{32,}"),
    ("an Anthropic key", r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    ("an sk- API key", r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-]{20,}"),
    ("an AWS access key", r"AKIA[0-9A-Z]{16}"),
    ("a Hugging Face token", r"(?<![A-Za-z0-9])hf_[A-Za-z0-9]{30,}"),
    ("a GitHub token", r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{30,}"),
    # A value with a digit in it, so identifiers like api_key=settings_value pass.
    ("an api_key value", r"(?i)api[_-]?key\s*[:=]\s*['\"]?(?=[\w\-]*\d)[\w\-]{16,}"),
)
KEYS = [(kind, re.compile(rx)) for kind, rx in KEY_PATTERNS]

EDIT_FIELDS = {"Write": ("content",), "Edit": ("new_string",), "NotebookEdit": ("new_source",)}
SHELL_TOOLS = ("Bash", "PowerShell")
ENV_OK_VERBS = {"test", "[", "ls", "dir", "test-path"}
ENV_CREATE = re.compile(r"^(cp|copy|copy-item|cpi)\s+(-\S+\s+)*\S*\.env\.example\s+\S*\.env$")


class Blocked(Exception):
    pass


def find_key(text: str) -> str | None:
    for kind, rx in KEYS:
        if rx.search(text):
            return kind
    return None


def check_text(text: str, where: str) -> None:
    kind = find_key(text)
    if kind:
        raise Blocked(f"{where} contains {kind}")


def names_env_file(token: str) -> bool:
    pieces = re.split(r"[\s'\"=(),:;]+", token)
    return any(p.lower().rsplit("/", 1)[-1] == ".env" for p in pieces)


def check_env_access(cmd: str) -> None:
    for seg in _shell.segments(cmd):
        messages = _shell.message_args(seg)
        if not any(names_env_file(t) for i, t in enumerate(seg) if i not in messages):
            continue
        if seg[0].lower() in ENV_OK_VERBS or ENV_CREATE.match(" ".join(seg).lower()):
            continue
        raise Blocked("the command names .env, which holds the API key")


def added_lines(diff: str) -> list[tuple[str, str]]:
    out, path = [], "?"
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++"):
            out.append((path, line[1:]))
    return out


def git(args: list[str], cwd: str) -> str | None:
    try:
        r = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=30,
            encoding="utf-8", errors="replace",
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def check_git(cmd: str, cwd: str) -> None:
    diffs = []
    if re.search(r"\bgit\b[^;&|\n]*\bcommit\b", cmd):
        diffs.append(git(["diff", "--cached", "-U0"], cwd))
        if re.search(r"\bcommit\b[^;&|\n]*\s-(a|-all|[a-z]*a[a-z]*)\b", cmd):
            diffs.append(git(["diff", "-U0"], cwd))
    if re.search(r"\bgit\b[^;&|\n]*\bpush\b", cmd):
        diffs.append(git(["log", "-p", "-U0", "--branches", "--not", "--remotes"], cwd))
    for diff in filter(None, diffs):
        for path, line in added_lines(diff):
            kind = find_key(line)
            if kind:
                raise Blocked(f"the changes being committed or pushed add {kind} in {path}")


def check(payload: dict) -> None:
    tool = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or "."
    if tool in EDIT_FIELDS:
        for field in EDIT_FIELDS[tool]:
            check_text(str(tool_input.get(field) or ""), f"the new text for {tool}")
    elif tool == "MultiEdit":
        for edit in tool_input.get("edits") or []:
            check_text(str(edit.get("new_string") or ""), "the new text for MultiEdit")
    elif tool in SHELL_TOOLS:
        cmd = tool_input.get("command", "")
        check_text(cmd, "the command")
        check_env_access(cmd)
        check_git(cmd, cwd)


def main() -> int:
    try:
        check(json.loads(sys.stdin.read()))
    except Blocked as e:
        print(
            f"Blocked by guard_secrets: {e}. Keys live only in the git-ignored .env, which a "
            "person fills in by hand; code reads them from the environment.",
            file=sys.stderr,
        )
        return 2
    except Exception as e:  # fail closed
        print(
            f"guard_secrets failed ({type(e).__name__}: {e}); blocking to be safe.", file=sys.stderr
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
