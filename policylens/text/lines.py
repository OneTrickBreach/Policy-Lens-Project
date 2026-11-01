"""Build a document's text one line at a time, recording each line's offsets (D-016).

Every line is normalized on its own, before it joins the text, and nothing touches the text
afterwards. So a recorded `(start, end)` always quotes its line exactly:
`text[start:end] == line.text`. The rules are the ones `docs/specs/ingest.md` fixes.
"""

import re
import unicodedata
from dataclasses import dataclass, field

# Characters other tools turn into line breaks (str.splitlines splits on every one of them) or
# drop, which would shift offsets: a Document refuses some, and none may reach the text.
_AS_SPACE = str.maketrans(dict.fromkeys("\u2028\u2029\x85\xa0\x0b\x1c\x1d\x1e", " "))
_SOURCE_WHITESPACE = re.compile(r"[ \t\r\n\f]+")


def normalize_line(raw: str) -> str:
    """One line as the text stores it: every character str.splitlines would split on, and
    non-breaking spaces, become spaces; a stray byte-order mark goes; whitespace runs become
    one space; the ends are trimmed; the result is NFC. Quotes, apostrophes and dashes are kept
    exactly as written."""
    line = raw.replace("\ufeff", "").translate(_AS_SPACE)
    return unicodedata.normalize("NFC", _SOURCE_WHITESPACE.sub(" ", line).strip())


@dataclass(frozen=True)
class Line:
    start: int
    end: int
    text: str
    source: dict  # where the line came from, e.g. its section and page position


@dataclass
class TextBuilder:
    """Appends lines with `\\n` between lines of a paragraph or list, and `\\n\\n` between
    paragraphs. Empty lines are dropped; a paragraph break asked for before one is kept."""

    lines: list[Line] = field(default_factory=list)
    _parts: list[str] = field(default_factory=list)
    _length: int = 0
    _break: bool = False

    def paragraph_break(self) -> None:
        """The next line starts a new paragraph."""
        self._break = True

    def add(self, raw: str, source: dict | None = None) -> Line | None:
        text = normalize_line(raw)
        if not text:
            return None
        sep = "" if not self._parts else "\n\n" if self._break else "\n"
        start = self._length + len(sep)
        self._parts += [sep, text]
        self._length = start + len(text)
        self._break = False
        line = Line(start, self._length, text, dict(source or {}))
        self.lines.append(line)
        return line

    def text(self) -> str:
        text = "".join(self._parts)
        for line in self.lines:  # part of the contract, so not an assert (python -O drops those)
            if text[line.start : line.end] != line.text:
                raise ValueError(f"a line moved after it was added: {line.text[:60]!r}")
        return text
