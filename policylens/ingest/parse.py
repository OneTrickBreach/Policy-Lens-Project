"""Parse the pinned LCD page into the policy Document (A6.1, D-016, D-029).

Two sections of the page are kept, selected by element ID, and turned into text line by line
(`docs/specs/ingest.md`): a `<br>`, the end of a `<p>` and the end of a list item each end a
line; paragraphs and lists are separated by a blank line; list items carry no bullets. The
offsets of every line are recorded as it is appended, so they index the stored text exactly.

    uv run python -m policylens.ingest.parse              # the pinned page, checked first
    uv run python -m policylens.ingest.parse --candidate  # a candidate page, for re-pinning
"""

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from policylens.config import CACHE_DIR
from policylens.ingest import lcd
from policylens.schemas import Document
from policylens.text import Line, TextBuilder

SECTIONS = ("lblCoverageIndication", "lblAssociatedInformation")
OWNER_ID = "L34220-v40"
OUT_DIR = CACHE_DIR / "policy"
DOCUMENT_PATH = OUT_DIR / "L34220-v40.document.json"
OFFSETS_PATH = OUT_DIR / "L34220-v40.offsets.json"

# Elements whose start and end each end a line (docs/specs/ingest.md). Lists end a line too.
_LINE_END = {"br", "p", "li", "div", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6"}
_LISTS = {"ul", "ol"}
_HIDDEN = {"script", "style"}  # their text is never policy text
# A whole character reference: all of its digits or letters, so "&#321;" is never read as
# "&#32" followed by "1;". Whether it is whitespace is decided by decoding it.
_ENTITY = re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);?")


class _Sections(HTMLParser):
    """Collects the kept sections' lines, in page order, into one TextBuilder."""

    def __init__(self, sections: tuple[str, ...], source: str):
        super().__init__(convert_charrefs=True)
        self.sections = sections
        self.builder = TextBuilder()
        self.found: list[str] = []
        self._source_lines = source.split("\n")  # getpos() counts lines by "\n"
        self._section: str | None = None
        # Open <span>s inside the current section. Only spans are counted: each section is a
        # <span>, and an unclosed <p> or <li> elsewhere must not stop us finding its end.
        self._depth = 0
        self._lists = 0
        self._hidden = 0
        self._buf: list[str] = []
        self._pos: tuple[int, int] | None = None

    @property
    def open_section(self) -> str | None:
        return self._section

    def _visible(self, line: int, col: int) -> tuple[int, int]:
        """The page position of the first visible character at or after (line, col)."""
        i, j = line - 1, col
        while i < len(self._source_lines):
            src = self._source_lines[i]
            if j >= len(src):
                i, j = i + 1, 0
            elif src[j].isspace():  # any whitespace written as itself, U+00A0 and U+3000 too
                j += 1
            elif (m := _ENTITY.match(src, j)) and html.unescape(m.group()).isspace():
                j = m.end()
            else:
                break
        return i + 1, j

    def _end_line(self) -> None:
        if self._pos is not None:  # None: only whitespace was seen, so there is no line
            source = {"section": self._section, "page_line": self._pos[0],
                      "page_col": self._pos[1]}  # fmt: skip
            self.builder.add("".join(self._buf), source)
        self._buf, self._pos = [], None

    def handle_starttag(self, tag, attrs):
        sid = dict(attrs).get("id")
        if self._section is not None and sid in self.sections:  # it would be read as this one
            raise ValueError(f"section {sid} opens inside section {self._section}")
        if self._section is None:
            if sid in self.sections:
                if sid in self.found:
                    raise ValueError(f"section {sid} appears twice on the page")
                if tag != "span":
                    raise ValueError(f"section {sid} is a <{tag}>, not a <span>")
                self._section, self._depth = sid, 1
                self.found.append(sid)
                self.builder.paragraph_break()
            return
        if tag == "span":
            self._depth += 1
        if tag in _HIDDEN:
            self._hidden += 1
        if tag in _LINE_END or tag in _LISTS:
            self._end_line()  # before any break, so the break falls after this line
        if tag == "p" and not self._lists:
            self.builder.paragraph_break()
        if tag in _LISTS:
            if not self._lists:
                self.builder.paragraph_break()
            self._lists += 1

    def handle_startendtag(self, tag, attrs):  # <br/>, <img/>: no depth change
        if self._section is not None and tag in _LINE_END:
            self._end_line()

    def handle_endtag(self, tag):
        if self._section is None:
            return
        if tag in _HIDDEN and self._hidden:
            self._hidden -= 1
        if tag in _LINE_END or tag in _LISTS:
            self._end_line()
        if tag == "p" and not self._lists:
            self.builder.paragraph_break()
        if tag in _LISTS and self._lists:
            self._lists -= 1
            if not self._lists:
                self.builder.paragraph_break()
        if tag == "span":
            self._depth -= 1
            if self._depth == 0:
                self._end_line()
                self._section, self._lists = None, 0

    def handle_data(self, data):
        if self._section is not None and data and not self._hidden:
            if self._pos is None and data.strip():
                self._pos = self._visible(*self.getpos())
            self._buf.append(data)


def parse_page(page: bytes, sections: tuple[str, ...] = SECTIONS) -> tuple[Document, list[Line]]:
    """The policy Document for a page, and the line map its offsets come from."""
    source = page.decode("utf-8")
    p = _Sections(sections, source)
    p.feed(source)
    p.close()
    if p.open_section:  # it would swallow everything after it, coding tables included
        raise ValueError(f"section {p.open_section} never closes")
    if missing := [s for s in sections if s not in p.found]:
        raise ValueError(f"sections not found on the page: {missing}")
    text = p.builder.text()
    doc = Document.build(kind="policy", owner_id=OWNER_ID, text=text, source=lcd.URL)
    for line in p.builder.lines:  # Document.build must not have changed the text
        if doc.text[line.start : line.end] != line.text:
            raise ValueError(f"the Document's text moved a line: {line.text[:60]!r}")
    return doc, p.builder.lines


def pinned_page() -> bytes:
    """The saved page, refused unless it is the one the manifest pins, or a later download
    whose policy text is the pinned text, as a fresh clone restores it (D-038)."""
    page = lcd.PAGE_PATH.read_bytes()
    lcd.check_page(page)
    pinned = lcd.load_manifest()
    if (got := lcd.page_sha256(page)) != pinned.sha256 and (
        parse_page(page)[0].sha256 != pinned.policy_text_sha256
    ):
        raise ValueError(f"the saved page hashes to {got}, and its policy text isn't the one "
                         "the manifest pins")  # fmt: skip
    return page


def load_policy() -> Document:
    """The policy Document, rebuilt from the pinned page (the saved JSON is only a copy). Its
    text is always the one the manifest pins."""
    doc = parse_page(pinned_page())[0]
    if doc.sha256 != lcd.load_manifest().policy_text_sha256:
        raise ValueError(
            f"the page's policy text {doc.document_id} isn't the one the manifest pins"
        )
    return doc


def write(doc: Document, lines: list[Line], out_dir: Path = OUT_DIR, stem: str = OWNER_ID):
    out_dir.mkdir(parents=True, exist_ok=True)
    doc_path, map_path = out_dir / f"{stem}.document.json", out_dir / f"{stem}.offsets.json"
    doc_path.write_text(doc.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
    rows = [{"start": ln.start, "end": ln.end, **ln.source} for ln in lines]
    offsets = {"document_id": doc.document_id, "lines": rows}
    map_path.write_text(json.dumps(offsets, indent=1) + "\n", encoding="utf-8", newline="\n")
    return doc_path, map_path


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--candidate",
        action="store_true",
        help=f"parse {lcd.CANDIDATE_PATH.name} instead, without the manifest check",
    )
    args = p.parse_args(argv)
    if args.candidate:
        candidate, _ = parse_page(lcd.CANDIDATE_PATH.read_bytes())
        pinned = load_policy()
        same = candidate.document_id == pinned.document_id
        print(f"pinned:    {pinned.document_id}\ncandidate: {candidate.document_id}")
        print("Same policy text: only the page around it changed." if same else
              "DIFFERENT policy text: a policy revision. Tell the policy steward.")  # fmt: skip
        return 0 if same else 1
    doc, lines = parse_page(pinned_page())
    paths = write(doc, lines)
    print(f"{doc.document_id}: {len(doc.text)} characters, {len(lines)} lines")
    print("Wrote " + ", ".join(str(path) for path in paths))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
