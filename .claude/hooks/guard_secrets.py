"""PreToolUse hook: no API key is ever written, echoed, read from .env, or committed.

Blocks (exit code 2) any of these (PLAN.md §15):
- a Write, Edit or NotebookEdit whose new text holds a key-shaped string;
- a Read of .env, or a Grep of it (by path, or by a glob that matches it);
- a Bash or PowerShell command that holds a key, or that names .env (or a glob matching it)
  other than to create it from .env.example, test that it exists, or pass it as --env-file;
- a `git commit` whose changes add a key: the staged diff, plus the working tree and untracked
  files when the same command runs `git add` or `commit -a`; a `git push` whose unpushed
  commits add one.

It reports where a key is and what kind, never the key. If the script fails, it blocks.
Stdlib only, so it runs before `uv sync`.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

try:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import _shell
    from guard_holdout import has_glob, matches, path_reason
except Exception as e:  # fail closed, even before main() runs
    print(f"guard_secrets could not start ({type(e).__name__}: {e}); blocking.", file=sys.stderr)
    sys.exit(2)

KEY_PATTERNS = (
    ("an OpenRouter key", r"sk-or-v1-[0-9a-f]{32,}"),
    ("an Anthropic key", r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    # Long and with several digits, so hyphenated names that merely start with "sk-" pass.
    ("an sk- API key", r"(?<![A-Za-z0-9])sk-(?=(?:[A-Za-z_\-]*\d){4})[A-Za-z0-9_\-]{32,}"),
    ("an AWS access key", r"AKIA[0-9A-Z]{16}"),
    ("a Hugging Face token", r"(?<![A-Za-z0-9])hf_[A-Za-z0-9]{30,}"),
    ("a GitHub token", r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{30,}"),
    # A quoted value with a digit in it, so identifiers like api_key=settings_v2 pass.
    ("an api_key value", r"(?i)api[_-]?key\s*[:=]\s*(['\"])(?=[\w\-]*\d)[\w\-]{16,}\1"),
)
KEYS = [(kind, re.compile(rx)) for kind, rx in KEY_PATTERNS]

EDIT_FIELDS = {"Write": ("content",), "Edit": ("new_string",), "NotebookEdit": ("new_source",)}
SHELL_TOOLS = ("Bash", "PowerShell")
ENV_OK_VERBS = {"test", "[", "ls", "dir", "test-path"}
ENV_CREATE = re.compile(r"^(cp|copy|copy-item|cpi)\s+(-\S+\s+)*\S*\.env\.example\s+\S*\.env$")
MAX_SCAN_BYTES = 2_000_000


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


def is_env_file(path: str) -> bool:
    name = re.split(r"[\\/]", path.strip())[-1].rstrip(". ").lower()
    return name == ".env"


def _piece_names_env(piece: str) -> bool:
    return is_env_file(piece) or (has_glob(piece) and matches(piece.lower(), ".env"))


# A shell argument holding any of these is code (python -c "..."), not a path.
CODE_CHARS = re.compile(r"[\s()=\[\]{}]")
# In code, a piece made only of these is an operator: 2 * 3, [*xs], **kwargs, x ** 2.
OPERATOR = re.compile(r"[*?]+")
STRING_LITERAL = re.compile(r"(['\"])((?:\\.|(?!\1).)*?)\1")


def names_env(token: str, *, code: bool = False) -> bool:
    """True if the token names .env or holds a glob that matches it.

    In code (a heredoc body, or an argument like `print(2 * 3)`), a bare `*` is
    multiplication or unpacking, so it doesn't count; a glob there has to be a string
    literal, such as `Path().glob("*")`, to count.
    """
    code = code or bool(CODE_CHARS.search(token))
    for piece in re.split(r"[\s'\"=(),:;]+", token):
        if code and OPERATOR.fullmatch(piece):
            continue
        if _piece_names_env(piece):
            return True
    return code and any(_piece_names_env(m.group(2)) for m in STRING_LITERAL.finditer(token))


def check_env_access(cmd: str) -> None:
    # A token that starts with `\.` is a regex such as '\.env'. A path has the backslash after
    # a directory instead (C:\repo\.env, .\.env), so only a token-initial one is neutralized.
    cmd = re.sub(r"(^|[\s'\"=])\\\.", "\\1\0.", cmd)
    outer, bodies = _shell.split_heredocs(cmd)
    for kind, body in bodies:
        if kind == "code" and (
            any(names_env(t, code=True) for t in _shell.tokens(body))
            or any(_piece_names_env(m.group(2)) for m in STRING_LITERAL.finditer(body))
        ):
            raise Blocked("the code names .env, which holds the API key")
    for seg in _shell.segments(outer):
        if not seg:
            continue
        skip = _shell.message_args(seg) | {
            i + 1 for i, t in enumerate(seg) if t.lower() == "--env-file"
        }
        if not any(names_env(t) for i, t in enumerate(seg) if i not in skip):
            continue
        words = [w.lower() for w in seg]
        if words[0] in ENV_OK_VERBS or words[:2] == ["git", "check-ignore"]:
            continue
        if ENV_CREATE.match(" ".join(words)):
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


def untracked_lines(cwd: str) -> list[tuple[str, str]]:
    """Lines of untracked, unignored files, skipping the holdout and anything binary or huge."""
    listing = git(["ls-files", "--others", "--exclude-standard", "-z"], cwd) or ""
    out = []
    for name in filter(None, listing.split("\0")):
        if path_reason(name.lower()):
            continue  # never read the holdout, even to scan it
        path = Path(cwd) / name
        try:
            if path.stat().st_size > MAX_SCAN_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" not in data:
            out += [(name, line) for line in data.decode("utf-8", "replace").splitlines()]
    return out


def check_git(cmd: str, cwd: str) -> None:
    lines: list[tuple[str, str]] = []
    if re.search(r"\bgit\b[^;&|\n]*\bcommit\b", cmd):
        lines += added_lines(git(["diff", "--cached", "-U0"], cwd) or "")
        adds = re.search(r"\bgit\b[^;&|\n]*\badd\b", cmd)
        commit_all = re.search(r"\bcommit\b[^;&|\n]*\s-(-all|[a-z]*a[a-z]*)\b", cmd)
        if adds or commit_all:
            lines += added_lines(git(["diff", "-U0"], cwd) or "")
        if adds:
            lines += untracked_lines(cwd)
    if re.search(r"\bgit\b[^;&|\n]*\bpush\b", cmd):
        log = git(["log", "-p", "-U0", "--branches", "--not", "--remotes"], cwd) or ""
        lines += added_lines(log)
    for path, line in lines:
        kind = find_key(line)
        if kind:
            raise Blocked(f"the changes being committed or pushed add {kind} in {path}")


def check(payload: dict) -> None:
    tool = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or "."
    if tool in EDIT_FIELDS:
        for field in EDIT_FIELDS[tool]:
            check_text(str(tool_input.get(field) or ""), f"the new text for {tool}")
    elif tool == "MultiEdit":
        for edit in tool_input.get("edits") or []:
            check_text(str(edit.get("new_string") or ""), "the new text for MultiEdit")
    elif tool == "Read":
        if is_env_file(tool_input.get("file_path") or ""):
            raise Blocked("it reads .env, which holds the API key")
    elif tool == "Grep":
        glob = (tool_input.get("glob") or "").lower()
        if is_env_file(tool_input.get("path") or "") or (glob and matches(glob, ".env")):
            raise Blocked("it searches .env, which holds the API key")
    elif tool in SHELL_TOOLS:
        cmd = tool_input.get("command") or ""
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
        reason = f"{type(e).__name__}: {e}"
        print(f"guard_secrets failed ({reason}); blocking to be safe.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
