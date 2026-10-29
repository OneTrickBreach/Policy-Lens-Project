"""Shell parsing shared by the guard hooks. Stdlib only.

Quote-aware: a quoted string, even one spanning lines, stays one token, while an unquoted
newline, `;`, `&&`, `||`, `|`, `&`, a redirect or a parenthesis ends a command segment.
Backslashes become forward slashes first, so Windows paths survive and escapes are ignored.
Heredoc bodies are split off first, because their lines are text or code, not commands.
"""

from __future__ import annotations

import re
import shlex

PUNCTUATION = ";&|<>()\n"
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
# A heredoc on one of these lines feeds a commit, tag, PR or issue message.
MESSAGE_LINE = re.compile(r"\bgit\b[^\n]*\b(commit|tag)\b|\bgh\s+(pr|issue|release)\b")
# ...and on one of these, it writes a file (the guard checks file writes by their path).
FILE_LINE = re.compile(r"\b(cat|tee)\b[^\n]*(>|\btee\b)")


def split_heredocs(cmd: str) -> tuple[str, list[tuple[str, str]]]:
    """The command without heredoc bodies, and each body with its kind: "message", "file"
    or "code" (a script fed to python, bash and the like)."""
    lines = cmd.split("\n")
    out, bodies, i = [], [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for m in HEREDOC.finditer(line):
            strip_tabs, delimiter = m.group(1) == "-", m.group(3)
            body = []
            while i < len(lines):
                current = lines[i]
                i += 1
                if (current.lstrip("\t") if strip_tabs else current) == delimiter:
                    break
                body.append(current)
            if MESSAGE_LINE.search(line):
                kind = "message"
            elif FILE_LINE.search(line):
                kind = "file"
            else:
                kind = "code"
            bodies.append((kind, "\n".join(body)))
    return "\n".join(out), bodies


def tokens(cmd: str) -> list[str]:
    text = cmd.replace("\\", "/")
    lex = shlex.shlex(text, posix=True, punctuation_chars=PUNCTUATION)
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.escape = ""
    lex.commenters = ""
    try:
        return list(lex)
    except ValueError:  # unbalanced quotes: fall back to a plain split
        return text.replace("\n", " ; ").split()


def segments(cmd: str) -> list[list[str]]:
    out, cur = [], []
    for t in tokens(cmd):
        if set(t) <= set(PUNCTUATION):
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        out.append(cur)
    return out


def message_args(seg: list[str]) -> set[int]:
    """Indexes of message text in a segment: a git commit or tag message, or a gh PR,
    issue or release title or body. Such text names no files."""
    words = [w.lower() for w in seg]
    if len(words) > 1 and words[0] == "git" and {"commit", "tag"} & set(words[1:4]):
        flags, joined = {"-m", "--message"}, True
    elif len(words) > 1 and words[0] == "gh" and words[1] in {"pr", "issue", "release"}:
        flags, joined = {"-t", "--title", "-b", "--body"}, False
    else:
        return set()
    skip = set()
    for i, w in enumerate(words):
        if w in flags and i + 1 < len(seg):
            skip.add(i + 1)
        elif any(w.startswith(f + "=") for f in flags if f.startswith("--")):
            skip.add(i)
        elif joined and re.fullmatch(r"-[a-z]+m", w) and i + 1 < len(seg):
            skip.add(i + 1)  # git commit -am "message"
    return skip
