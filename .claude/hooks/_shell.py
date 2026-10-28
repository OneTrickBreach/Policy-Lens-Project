"""Shell parsing shared by the guard hooks. Stdlib only.

Quote-aware: a quoted string, even one spanning lines, stays one token, while an unquoted
newline, `;`, `&&`, `||`, `|`, `&`, a redirect or a parenthesis ends a command segment.
Backslashes become forward slashes first, so Windows paths survive and escapes are ignored.
"""

from __future__ import annotations

import shlex

PUNCTUATION = ";&|<>()\n"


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
    """Indexes of commit or tag message text in a git segment, which names no files."""
    words = [w.lower() for w in seg]
    if not words or words[0] != "git" or not {"commit", "tag"} & set(words[1:4]):
        return set()
    skip = set()
    for i, w in enumerate(words):
        if w in ("-m", "--message") and i + 1 < len(seg):
            skip.add(i + 1)
        elif w.startswith("--message=") or (w.startswith("-") and w.endswith("m") and len(w) <= 4):
            if w.startswith("--message="):
                skip.add(i)
            elif i + 1 < len(seg):
                skip.add(i + 1)  # -am "message"
    return skip
