"""PreToolUse hook: keep every tool call away from the holdout (D-008, PLAN.md §15).

Guarded: data/gold/holdout.jsonl, data/gold/silver_holdout.jsonl, and everything under
data/cases/holdout/. A call is blocked (exit code 2, reason on stderr) when it names one of
them, directly or through backslashes, case changes, relative paths, `cd`, globs, or a
recursive command aimed at data/ or the repo root. If this script itself fails, it blocks.

This is a seatbelt against accidents, not a sandbox. A script can still open the holdout by
building the path at run time; eval/holdout.py is the second wall (PLAN.md §11.3). Stdlib
only, so it runs before `uv sync`.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import sys
from pathlib import Path

import _shell  # sits next to this script

GUARDED_FILES = ("data/gold/holdout.jsonl", "data/gold/silver_holdout.jsonl")
GUARDED_DIRS = ("data/cases/holdout",)
GUARDED_NAMES = ("holdout.jsonl", "silver_holdout.jsonl")
# Directories inside data/ that hold a guarded path. Naming one in a command is blocked.
GUARDED_ANCESTORS = ("data", "data/gold", "data/cases")

FILE_TOOLS = {
    "Read": "file_path",
    "Write": "file_path",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}
SHELL_TOOLS = ("Bash", "PowerShell")

CD_VERBS = {"cd", "pushd", "set-location", "sl", "chdir"}
MKDIR_VERBS = {"mkdir", "md", "new-item", "ni"}
# Verbs that read or copy a whole tree when given a recursive flag.
RECURSIVE_WITH_FLAG = {
    "grep", "egrep", "fgrep", "cp", "mv", "rm", "copy", "copy-item", "cpi",
    "remove-item", "ri", "del", "select-string", "sls",
}  # fmt: skip
RECURSIVE_ALWAYS = {"tar", "zip", "7z", "rsync", "robocopy", "xcopy", "scp"}
FIND_ACTIONS = {"-exec", "-execdir", "-ok", "-okdir", "-delete"}
CODE_CHARS = re.compile(r"[\n()=;,'\"]")
RG_NO_IGNORE = re.compile(r"^(-u+|--no-ignore(-dot|-files|-parent)?)$")

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


class Blocked(Exception):
    pass


def norm(path: str) -> str:
    """Lowercase, forward slashes, and Git Bash or WSL drive prefixes rewritten as `d:/`."""
    p = path.strip().replace("\\", "/").lower()
    p = re.sub(r"/{2,}", "/", p)
    m = re.match(r"^/(?:mnt/)?([a-z])(/.*)?$", p)
    if m:
        p = f"{m.group(1)}:{m.group(2) or '/'}"
    return p


ROOT_N = posixpath.normpath(norm(str(ROOT)))
SAMPLES = (
    *(f"{ROOT_N}/{g}" for g in GUARDED_FILES),
    f"{ROOT_N}/data/cases/holdout",
    f"{ROOT_N}/data/cases/holdout/case.jsonl",
    f"{ROOT_N}/data/cases/holdout/sub/case.jsonl",
)


def is_abs(p: str) -> bool:
    return p.startswith("/") or re.match(r"^[a-z]:/", p) is not None


def resolve(token: str, base: str) -> str:
    p = norm(token)
    if not is_abs(p):
        p = base.rstrip("/") + "/" + p
    return posixpath.normpath(p)


def rel_to_root(p: str) -> str | None:
    if p == ROOT_N:
        return ""
    if p.startswith(ROOT_N + "/"):
        return p[len(ROOT_N) + 1 :]
    return None


def path_reason(p: str) -> str | None:
    """Why a normalized path is guarded, matching in any clone or worktree, or None."""
    q = "/" + p.strip("/") + "/"
    for g in GUARDED_FILES + GUARDED_DIRS:
        if f"/{g}/" in q:
            return f"it names {g}"
    name = posixpath.basename(p.rstrip("/"))
    if name in GUARDED_NAMES:
        return f"it names a file called {name}"
    return None


def has_glob(s: str) -> bool:
    return any(c in s for c in "*?[") or ("{" in s and "," in s and "}" in s)


def glob_to_regex(g: str) -> str:
    out, i = [], 0
    while i < len(g):
        c = g[i]
        if g.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if g.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if c == "*":
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        elif c == "[" and "]" in g[i + 1 :] and g.index("]", i + 1) > i + 1:
            # A class with members, like [hH]. An empty `[]` is a literal, as in bash.
            j = g.index("]", i + 1)
            body = g[i + 1 : j]
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append("[" + re.sub(r"([\\\[\]])", r"\\\1", body) + "]")
            i = j + 1
            continue
        elif c == "{" and "}" in g[i + 1 :]:
            j = g.index("}", i + 1)
            out.append("(?:" + "|".join(glob_to_regex(a) for a in g[i + 1 : j].split(",")) + ")")
            i = j + 1
            continue
        else:
            out.append(re.escape(c))
        i += 1
    return "".join(out)


def glob_matches(pattern: str, candidates) -> bool:
    try:
        rx = re.compile(glob_to_regex(pattern))
    except re.error:
        rx = re.compile(re.escape(pattern))  # not a glob a shell could expand; match literally
    return any(rx.fullmatch(c) for c in candidates)


def glob_reason(token: str, bases: list[str]) -> str | None:
    t = norm(token)
    for base in bases:
        target = t if is_abs(t) else base.rstrip("/") + "/" + t
        if glob_matches(posixpath.normpath(target), SAMPLES):
            return f"the pattern {token!r} can match a holdout path"
    if "/" not in t and glob_matches(t, (*GUARDED_NAMES, "holdout")):
        return f"the pattern {token!r} can match a holdout file name"
    return None


# ---- File tools ---------------------------------------------------------------------------


def check_file_tool(path: str, cwd: str) -> None:
    reason = path_reason(resolve(path, cwd))
    if reason:
        raise Blocked(reason)


def check_glob_tool(tool_input: dict, cwd: str) -> None:
    base = resolve(tool_input["path"], cwd) if tool_input.get("path") else cwd
    pattern = tool_input.get("pattern", "")
    reason = path_reason(base) or (
        glob_reason(pattern, [base]) if has_glob(pattern) else path_reason(resolve(pattern, base))
    )
    if reason:
        raise Blocked(reason)


def check_grep_tool(tool_input: dict, cwd: str) -> None:
    target = resolve(tool_input["path"], cwd) if tool_input.get("path") else cwd
    reason = path_reason(target)
    if not reason and rel_to_root(target) in GUARDED_ANCESTORS:
        reason = f"it searches {rel_to_root(target)}/, which holds the holdout"
    glob = tool_input.get("glob")
    # A ripgrep glob overrides .ignore, so one that can match a holdout file re-includes it.
    if not reason and glob:
        reason = glob_reason(glob, [target, ROOT_N])
    if reason:
        raise Blocked(reason)


# ---- Shell tools --------------------------------------------------------------------------


def verb_of(seg: list[str]) -> str:
    words = [w for w in seg if not re.match(r"^\w+=", w)]
    return norm(words[0]).rsplit("/", 1)[-1].removesuffix(".exe") if words else ""


def subtokens(token: str) -> list[str]:
    # Split code strings (python -c "...") into path-sized pieces; keep `d:/` drive colons.
    parts = re.split(r"[\s;|&()<>=,'\"`+]+|:(?!/)", token)
    return [p for p in parts if p and p != token]


def cd_targets(segs: list[list[str]], cwd: str) -> list[str]:
    bases = [cwd]
    for seg in segs:
        args = [a for a in seg[1:] if not a.startswith("-") and a.lower() != "/d"]
        if verb_of(seg) in CD_VERBS and args:
            bases += [resolve(args[0], b) for b in list(bases)]
        if verb_of(seg) == "git" and "-C" in seg[:-1]:
            bases.append(resolve(seg[seg.index("-C") + 1], cwd))
    return bases


def token_reason(token: str, bases: list[str], *, whole: bool, allow_ancestor: bool) -> str | None:
    t = norm(token)
    if not t:
        return None
    name = posixpath.basename(t.rstrip("/"))
    if name in GUARDED_NAMES:
        return f"it names a file called {name}"
    if has_glob(t):
        # A whole token that reads like code (python -c "...") is not one glob; its pieces
        # are checked one by one as subtokens instead.
        if whole and CODE_CHARS.search(token):
            return None
        return glob_reason(token, bases)
    for base in bases:
        p = resolve(t, base)
        reason = path_reason(p)
        if reason:
            return reason
        rel = rel_to_root(p)
        if rel in GUARDED_ANCESTORS and not allow_ancestor and (whole or "/" in t):
            return f"it names {rel}/, which holds the holdout"
    return None


def is_recursive_flag(arg: str) -> bool:
    a = arg.lower()
    if a in {"--recursive", "-recurse", "-recursive", "-a", "--archive", "/s", "/e"}:
        return True
    return re.match(r"^-[a-z]{1,4}$", a) is not None and "r" in a


def recursive_reason(seg: list[str], bases: list[str]) -> str | None:
    verb = verb_of(seg)
    args = seg[1:]
    if verb == "rg":
        if any(RG_NO_IGNORE.match(a) for a in args):
            return "ripgrep without ignore files would search the holdout"
        return None
    if verb == "find":
        recursive = any(a in FIND_ACTIONS for a in args) or "xargs" in seg
    else:
        recursive = verb in RECURSIVE_ALWAYS or (
            verb in RECURSIVE_WITH_FLAG and any(is_recursive_flag(a) for a in args)
        )
    if not recursive:
        return None
    for a in args:
        if a.startswith("-"):
            continue
        for base in bases:
            p = resolve(a, base)
            rel = rel_to_root(p)
            if rel in ("", *GUARDED_ANCESTORS) or ROOT_N.startswith(p.rstrip("/") + "/"):
                return f"`{verb}` would walk {rel or 'the repo root'}, which holds the holdout"
    return None


def check_shell(cmd: str, cwd: str) -> None:
    segs = _shell.segments(cmd)
    bases = cd_targets(segs, cwd)
    for seg in segs:
        allow_ancestor = verb_of(seg) in MKDIR_VERBS
        messages = _shell.message_args(seg)
        for i, tok in enumerate(seg):
            if i in messages:
                continue
            reason = token_reason(tok, bases, whole=True, allow_ancestor=allow_ancestor)
            for sub in subtokens(tok):
                if reason:
                    break
                reason = token_reason(sub, bases, whole=False, allow_ancestor=allow_ancestor)
            if reason:
                raise Blocked(reason)
        reason = recursive_reason(seg, bases)
        if reason:
            raise Blocked(reason)


# ---- Entry point --------------------------------------------------------------------------


def check(payload: dict) -> None:
    tool = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    cwd = posixpath.normpath(norm(payload.get("cwd") or str(ROOT)))
    if tool in FILE_TOOLS:
        check_file_tool(tool_input.get(FILE_TOOLS[tool], ""), cwd)
    elif tool == "Glob":
        check_glob_tool(tool_input, cwd)
    elif tool == "Grep":
        check_grep_tool(tool_input, cwd)
    elif tool in SHELL_TOOLS:
        check_shell(tool_input.get("command", ""), cwd)


def main() -> int:
    try:
        check(json.loads(sys.stdin.read()))
    except Blocked as e:
        print(
            f"Blocked by guard_holdout (D-008): {e}. Holdout files are opened only by a person, "
            "at a scheduled read. Use dev data (data/cases/dev/, data/gold/dev.jsonl) or name "
            "a narrower path.",
            file=sys.stderr,
        )
        return 2
    except Exception as e:  # fail closed
        print(
            f"guard_holdout failed ({type(e).__name__}: {e}); blocking to be safe.", file=sys.stderr
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
