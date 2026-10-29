"""PreToolUse hook: keep every tool call away from the holdout (D-008, PLAN.md §15).

Guarded: data/gold/holdout.jsonl, data/gold/silver_holdout.jsonl, and everything under
data/cases/holdout/. A call is blocked (exit code 2, reason on stderr) when it can reach one
of them:
- by naming it, through backslashes, case, `..`, trailing dots, `cd`, `git -C`, or the
  policylens/config.py constants that hold the paths;
- by a glob that can match it, or a case file inside data/cases/holdout/;
- by a recursive read or copy of data/, data/gold/, data/cases/ or the repo root.
If this script fails, it blocks.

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
from functools import lru_cache
from pathlib import Path

try:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import _shell
except Exception as e:  # fail closed, even before main() runs
    print(f"guard_holdout could not start ({type(e).__name__}: {e}); blocking.", file=sys.stderr)
    sys.exit(2)

GUARDED_FILES = ("data/gold/holdout.jsonl", "data/gold/silver_holdout.jsonl")
GUARDED_DIRS = ("data/cases/holdout",)
GUARDED_NAMES = ("holdout.jsonl", "silver_holdout.jsonl")
# Directories inside data/ that hold a guarded path: reading or copying them whole is blocked.
GUARDED_ANCESTORS = ("data", "data/gold", "data/cases")
# The names policylens/config.py gives the guarded paths.
GUARDED_IDENTIFIERS = re.compile(r"\b(gold_holdout|silver_holdout|cases_holdout_dir)\b")
# Case files are JSON or JSON Lines, so a name pattern that can match one reaches
# data/cases/holdout/ whenever the search covers it.
CASE_FILE_EXTENSIONS = (".jsonl", ".json")
TARGETS = tuple((tuple(g.split("/")), False) for g in GUARDED_FILES) + tuple(
    (tuple(d.split("/")), True) for d in GUARDED_DIRS
)

FILE_TOOLS = {
    "Read": "file_path",
    "Write": "file_path",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}
SHELL_TOOLS = ("Bash", "PowerShell")

CD_VERBS = {"cd", "pushd", "set-location", "sl", "chdir"}
GREP_VERBS = {"grep", "egrep", "fgrep"}
# grep flags that take the next word as their value.
GREP_VALUE_FLAGS = {
    "-e", "-f", "-m", "-A", "-B", "-C", "--regexp", "--file", "--max-count", "--context",
    "--after-context", "--before-context", "--include", "--exclude", "--exclude-dir", "--label",
}  # fmt: skip
# Verbs that read or copy a whole tree when given a recursive flag, or always.
RECURSIVE_WITH_FLAG = {
    "cp", "mv", "rm", "copy", "copy-item", "cpi", "remove-item", "ri", "del",
    "select-string", "sls", "chmod", "chown",
}  # fmt: skip
RECURSIVE_ALWAYS = {"tar", "zip", "7z", "rsync", "robocopy", "xcopy", "scp"}
# Listing a tree shows only names, unless it is piped into something that reads the files.
LISTING_VERBS = {"ls", "dir", "gci", "get-childitem", "tree"}
READERS = {
    "get-content", "gc", "cat", "type", "select-string", "sls", "grep", "rg", "xargs",
    "foreach-object", "%", "copy-item", "cp", "head", "tail", "more", "less", "python",
}  # fmt: skip
FIND_ACTIONS = {"-exec", "-execdir", "-ok", "-okdir", "-delete"}
# Flags whose value is a file-name pattern applied anywhere under the search roots.
NAME_GLOB_FLAGS = {"-name", "-iname", "-g", "--glob", "--iglob", "--include", "-include", "-filter"}
RG_NO_IGNORE = re.compile(r"^(-u+|--no-ignore(-dot|-files|-parent)?)$")
CODE_CHARS = re.compile(r"[\n()=;'\"]")  # not commas: brace globs have them too

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


class Blocked(Exception):
    pass


def norm(path: str) -> str:
    """Lowercase, forward slashes, Git Bash and WSL drive prefixes as `d:/`, and no trailing
    dots or spaces on names (Windows drops them: "holdout.jsonl." opens holdout.jsonl)."""
    p = path.strip().replace("\\", "/").lower()
    p = re.sub(r"/{2,}", "/", p)
    m = re.match(r"^/(?:mnt/)?([a-z])(/.*)?$", p)
    if m:
        p = f"{m.group(1)}:{m.group(2) or '/'}"
    return "/".join(s if s in (".", "..") else (s.rstrip(". ") or s) for s in p.split("/"))


ROOT_N = posixpath.normpath(norm(str(ROOT)))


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


def covers_holdout(p: str) -> bool:
    """True if a search rooted at `p` would walk into a guarded path: this checkout's root or
    data directories, anything above them, or another checkout (a worktree, a clone)."""
    if rel_to_root(p) in ("", *GUARDED_ANCESTORS) or ROOT_N.startswith(p.rstrip("/") + "/"):
        return True
    if p.endswith(("/data", "/data/gold", "/data/cases")):
        return True
    return any(os.path.isdir(f"{p}/{d}") for d in ("data/gold", "data/cases"))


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


# ---- Globs --------------------------------------------------------------------------------


def has_glob(s: str) -> bool:
    return any(c in s for c in "*?[") or ("{" in s and "," in s and "}" in s)


def expand_braces(g: str, limit: int = 64) -> list[str]:
    """Bash-style brace expansion, innermost first, so {a,{b,c}d} becomes a, bd, cd."""
    out, todo = [], [g]
    while todo and len(out) + len(todo) <= limit:
        s = todo.pop()
        m = re.search(r"\{([^{}]*,[^{}]*)\}", s)
        if not m:
            out.append(s)
            continue
        todo += [s[: m.start()] + alt + s[m.end() :] for alt in m.group(1).split(",")]
    return out + todo


def glob_to_regex(g: str) -> str:
    """One brace-free glob component (or path) as a regex. An empty [] is literal, as in bash."""
    out, i = [], 0
    while i < len(g):
        c = g[i]
        if c == "*":
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        elif c == "[" and "]" in g[i + 2 :]:
            j = g.index("]", i + 2)
            body = g[i + 1 : j]
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append("[" + re.sub(r"([\\\[\]])", r"\\\1", body) + "]")
            i = j + 1
            continue
        else:
            out.append(re.escape(c))
        i += 1
    return "".join(out)


@lru_cache(maxsize=4096)
def matches(part: str, name: str) -> bool:
    try:
        rx = re.compile(glob_to_regex(part.replace("**", "*")))
    except re.error:
        rx = re.compile(re.escape(part))  # not a glob a shell could expand: match literally
    return rx.fullmatch(name) is not None


def witness(part: str, star: str) -> str:
    """A name that `part` matches, with every `*` replaced by `star`."""
    out, i = [], 0
    while i < len(part):
        c = part[i]
        if c == "*":
            out.append(star)
            while i + 1 < len(part) and part[i + 1] == "*":
                i += 1
        elif c == "?":
            out.append("x")
        elif c == "[" and "]" in part[i + 2 :]:
            j = part.index("]", i + 2)
            body = part[i + 1 : j]
            out.append(next(ch for ch in "hxq0_" if ch not in body) if body[0] == "!" else body[0])
            i = j
        else:
            out.append(c)
        i += 1
    return "".join(out)


def case_file_like(part: str) -> bool:
    """Can this name pattern match some JSON or JSON Lines file name?"""
    if part == "**":
        return True
    return any(
        w.endswith(CASE_FILE_EXTENSIONS) and matches(part, w)
        for w in (witness(part, s) for s in ("", "x", "x.jsonl", "x.json"))
    )


def reach(parts: tuple[str, ...]) -> str | None:
    """How far a glob's path components get: "guarded" if they can match a guarded path or a
    case file inside data/cases/holdout/, "ancestor" if only a directory that holds one."""
    best = None
    for target, is_dir in TARGETS:
        found = _reach(parts, target, is_dir)
        if found == "guarded":
            return found
        best = best or found
    return best


@lru_cache(maxsize=4096)
def _reach(parts: tuple[str, ...], target: tuple[str, ...], is_dir: bool) -> str | None:
    def go(gi: int, ti: int) -> str | None:
        if gi == len(parts):
            return "guarded" if ti == len(target) else ("ancestor" if ti else None)
        part = parts[gi]
        if part == "**":
            if ti == len(target):  # ** has reached the guarded path itself
                if gi + 1 == len(parts):
                    return "guarded"
                return "guarded" if is_dir and case_file_like(parts[-1]) else None
            results = (go(gi + 1, ti), go(gi, ti + 1))
            return "guarded" if "guarded" in results else ("ancestor" if any(results) else None)
        if ti == len(target):
            return "guarded" if is_dir and case_file_like(parts[-1]) else None
        return go(gi + 1, ti + 1) if matches(part, target[ti]) else None

    return go(0, 0)


def glob_reach(token: str, bases: list[str]) -> str | None:
    """The worst `reach` of a path glob, resolved from each base, in this checkout or any
    other one it points into (a worktree, a clone)."""
    best = None
    for pattern in expand_braces(norm(token)):
        for base in bases:
            target = posixpath.normpath(pattern if is_abs(pattern) else f"{base}/{pattern}")
            roots = {ROOT_N} | {target[: m.start()] for m in re.finditer(r"/data/", target)}
            for root in roots:
                if target.startswith(root + "/"):
                    found = reach(tuple(target[len(root) + 1 :].split("/")))
                    if found == "guarded":
                        return found
                    best = best or found
    return best


def name_glob_hits(pattern: str) -> bool:
    """Can a file-name pattern match a guarded file name, or a case file in the holdout?"""
    return any(
        any(matches(p, n) for n in GUARDED_NAMES) or case_file_like(p)
        for p in expand_braces(norm(pattern))
    )


# ---- File tools ---------------------------------------------------------------------------


def check_file_tool(path: str, cwd: str) -> None:
    reason = path_reason(resolve(path, cwd))
    if reason:
        raise Blocked(reason)


def check_glob_tool(tool_input: dict, cwd: str) -> None:
    base = resolve(tool_input["path"], cwd) if tool_input.get("path") else cwd
    pattern = tool_input.get("pattern") or ""
    reason = path_reason(base)
    if not reason and has_glob(pattern):
        if glob_reach(pattern, [base]) == "guarded":
            reason = f"the pattern {pattern!r} can match a holdout path"
    elif not reason:
        reason = path_reason(resolve(pattern, base))
    if reason:
        raise Blocked(reason)


def check_grep_tool(tool_input: dict, cwd: str) -> None:
    target = resolve(tool_input["path"], cwd) if tool_input.get("path") else cwd
    reason = path_reason(target)
    if not reason and rel_to_root(target) in GUARDED_ANCESTORS:
        reason = f"it searches {rel_to_root(target)}/, which holds the holdout"
    glob = tool_input.get("glob")
    # A ripgrep glob overrides .ignore, so one that can match a holdout file re-includes it.
    if not reason and glob and covers_holdout(target):
        hit = glob_reach(glob, [target]) == "guarded" if "/" in glob else name_glob_hits(glob)
        if hit:
            reason = f"the glob {glob!r} would re-include holdout files the search skips"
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


def cwd_history(segs: list[list[str]], cwd: str) -> list[str]:
    """Every directory the command can be in: the start, each `cd`, each `git -C`."""
    current, seen = cwd, [cwd]
    for seg in segs:
        verb = verb_of(seg)
        args = [a for a in seg[1:] if not a.startswith("-") and a.lower() != "/d"]
        if verb in CD_VERBS and args:
            current = resolve(args[0], current)
            seen.append(current)
        if verb == "git" and "-C" in seg[:-1]:
            seen.append(resolve(seg[seg.index("-C") + 1], current))
    return list(dict.fromkeys(seen))


def starts_in_a_known_safe_place(segs: list[list[str]], cwd: str) -> bool:
    """True if the command first cds somewhere that holds no holdout. The session's cwd is
    not a reliable guide to the shell's, so only then is a slash-free glob trusted."""
    if not segs or verb_of(segs[0]) not in CD_VERBS:
        return False
    args = [a for a in segs[0][1:] if not a.startswith("-") and a.lower() != "/d"]
    if not args:
        return False
    target = resolve(args[0], cwd)
    return rel_to_root(target) not in GUARDED_ANCESTORS and not path_reason(target)


def is_recursive_flag(arg: str) -> bool:
    a = arg.lower()
    if a in {"--recursive", "-recurse", "-recursive", "-a", "--archive", "/s", "/e"}:
        return True
    return re.fullmatch(r"-[a-z]{1,4}", a) is not None and "r" in a


def grep_paths(args: list[str]) -> list[str]:
    words, explicit_pattern, skip = [], False, False
    for a in args:
        if skip:
            skip = False
        elif a in GREP_VALUE_FLAGS:
            skip = True
            explicit_pattern |= a in {"-e", "-f", "--regexp", "--file"}
        elif a.startswith(("--regexp=", "--file=")):
            explicit_pattern = True
        elif not a.startswith("-"):
            words.append(a)
    return words if explicit_pattern else words[1:]


def operands(args: list[str]) -> list[str]:
    return [a for a in args if not a.startswith("-")]


def tree_operands(seg: list[str], piped: bool, xargs: bool) -> list[str] | None:
    """The paths a recursive read or copy walks (default: the cwd), or None if `seg` isn't one."""
    verb, args = verb_of(seg), seg[1:]
    recursive = any(is_recursive_flag(a) for a in args)
    if verb == "git":
        found = operands(args[1:]) if args[:1] == ["archive"] else None
    elif verb in RECURSIVE_ALWAYS:
        found = operands(args)
    elif verb == "find":
        if not (xargs or any(a in FIND_ACTIONS for a in args)):
            return None
        found = []
        for a in args:
            if a.startswith(("-", "(", "!")):
                break
            found.append(a)
    elif verb in GREP_VERBS:
        found = grep_paths(args) if recursive else None
    elif verb in RECURSIVE_WITH_FLAG:
        found = operands(args) if recursive else None
    elif verb in LISTING_VERBS:
        found = operands(args) if recursive and piped else None
    else:
        found = None
    if found is None:
        return None
    return found or ["."]


def name_glob_values(seg: list[str]) -> list[str]:
    values = []
    for i, a in enumerate(seg):
        low = a.lower()
        if low in NAME_GLOB_FLAGS and i + 1 < len(seg):
            values.append(seg[i + 1])
        for prefix in ("--glob=", "--iglob=", "--include=", "-g="):
            if low.startswith(prefix):
                values.append(a[len(prefix) :])
    return [v for v in values if not v.startswith("!")]  # "!pattern" excludes


def search_roots(seg: list[str], bases: list[str]) -> list[str]:
    """Directories a search command names, or its possible cwds if it names none."""
    roots = [
        p
        for a in seg[1:]
        if not a.startswith("-")
        for base in bases
        if os.path.isdir(p := resolve(a, base))
    ]
    return roots or bases


def token_reason(
    token: str, bases: list[str], *, whole: bool, trust_slashless: bool, tree_op: bool
) -> str | None:
    t = norm(token)
    if not t:
        return None
    ident = GUARDED_IDENTIFIERS.search(t)
    if ident:
        return f"it uses {ident.group(0).upper()} from policylens/config.py, a holdout path"
    name = posixpath.basename(t.rstrip("/"))
    if name in GUARDED_NAMES:
        return f"it names a file called {name}"
    if has_glob(t):
        # A whole token that reads like code (python -c "...") is not one glob; its pieces
        # are checked one by one as subtokens instead.
        if whole and CODE_CHARS.search(token):
            return None
        found = glob_reach(t, bases)
        if found == "guarded" or (found == "ancestor" and tree_op):
            return f"the pattern {token!r} can match a holdout path"
        if "/" in t or trust_slashless or (not whole and not re.search(r"[^*?]", t)):
            return None  # a bare * inside code is multiplication, not a glob
        if any(matches(p, n) for p in expand_braces(t) for n in GUARDED_NAMES):
            return f"the pattern {token!r} can match a holdout file in the shell's directory"
        return None
    for base in bases:
        p = resolve(t, base)
        reason = path_reason(p)
        if reason:
            return reason
        rel = rel_to_root(p)
        # Naming data/ is fine; walking it whole, or building paths under it in code, isn't.
        if rel in GUARDED_ANCESTORS and (tree_op or (not whole and "/" in t)):
            return f"it reaches into {rel}/, which holds the holdout"
    return None


def check_segment(seg: list[str], bases: list[str], *, piped, xargs, trust_slashless) -> None:
    tree = tree_operands(seg, piped, xargs)
    messages = _shell.message_args(seg)
    flags = dict(trust_slashless=trust_slashless, tree_op=tree is not None)
    for i, tok in enumerate(seg):
        if i in messages:
            continue
        reason = token_reason(tok, bases, whole=True, **flags)
        for sub in subtokens(tok):
            if reason:
                break
            reason = token_reason(sub, bases, whole=False, **flags)
        if reason:
            raise Blocked(reason)
    verb = verb_of(seg)
    for path in tree or []:
        for base in bases:
            p = resolve(path, base)
            if covers_holdout(p):
                where = rel_to_root(p) or "the repo root"
                raise Blocked(f"`{verb}` would walk {where}, which holds the holdout")
    if verb == "rg" and any(RG_NO_IGNORE.match(a) for a in seg[1:]):
        raise Blocked("ripgrep without ignore files would search the holdout")
    for pattern in name_glob_values(seg):
        if any(covers_holdout(r) for r in search_roots(seg, bases)) and name_glob_hits(pattern):
            raise Blocked(f"the name pattern {pattern!r} can match holdout files")


def check_shell(cmd: str, cwd: str) -> None:
    outer, bodies = _shell.split_heredocs(cmd)
    segs = _shell.segments(outer)
    bases = cwd_history(segs, cwd)
    context = dict(
        piped=any(verb_of(s) in READERS for s in segs[1:]),
        xargs=any(verb_of(s) == "xargs" for s in segs),
        trust_slashless=starts_in_a_known_safe_place(segs, cwd),
    )
    for seg in segs:
        check_segment(seg, bases, **context)
    for kind, body in bodies:
        if kind != "code":  # message text, or a file whose path was already checked
            continue
        for piece in subtokens(body):
            reason = token_reason(piece, bases, whole=False, trust_slashless=False, tree_op=False)
            if reason:
                raise Blocked(reason)


# ---- Entry point --------------------------------------------------------------------------


def check(payload: dict) -> None:
    tool = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") or {}
    cwd = posixpath.normpath(norm(payload.get("cwd") or str(ROOT)))
    if tool in FILE_TOOLS:
        check_file_tool(tool_input.get(FILE_TOOLS[tool]) or "", cwd)
    elif tool == "Glob":
        check_glob_tool(tool_input, cwd)
    elif tool == "Grep":
        check_grep_tool(tool_input, cwd)
    elif tool in SHELL_TOOLS:
        check_shell(tool_input.get("command") or "", cwd)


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
        reason = f"{type(e).__name__}: {e}"
        print(f"guard_holdout failed ({reason}); blocking to be safe.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
