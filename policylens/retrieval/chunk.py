"""Split a case's documents into retrieval chunks that keep their offsets (C6.1, D-016).

A chunk is a window of whole sentences or lines, so a retrieved passage maps straight back
to a span: `chunk.text == document.text[chunk.start:chunk.end]`, by construction. Chunks
overlap by one unit where the window has room for it, so a fact that straddles a boundary
is usually still whole in one of them; no chunk ever sits wholly inside another.
Every non-whitespace character of a document lands in at least one chunk.
"""

import re
from dataclasses import dataclass

from policylens.schemas import Document, PARequest

MAX_CHARS = 600  # about 150 tokens: fits the reranker and stage 2's context with room to spare
OVERLAP_UNITS = 1
# Units end at line breaks and at sentence ends (., ! or ? then whitespace, before a capital,
# a digit, or an opening quote or bracket). Abbreviations may split a sentence early; the
# packing below puts the pieces back together.
_SEPARATOR = re.compile(r"\s*\n\s*|(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")


@dataclass(frozen=True)
class Chunk:
    document_id: str
    start: int
    end: int
    text: str

    @property
    def chunk_id(self) -> str:
        return f"{self.document_id}#{self.start}-{self.end}"


def chunker_version(max_chars: int = MAX_CHARS, overlap_units: int = OVERLAP_UNITS) -> str:
    return f"chunk-v1-{max_chars}-{overlap_units}"


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _split_long(text: str, start: int, end: int, max_chars: int) -> list[tuple[int, int]]:
    """Cut a unit longer than max_chars at whitespace, or hard at max_chars if there is none."""
    pieces = []
    while end - start > max_chars:
        limit = start + max_chars  # the piece is text[start:cut], so cut <= limit
        cut = next((c for c in range(limit, start, -1) if text[c].isspace()), limit)
        piece = _trim(text, start, cut)
        if piece[0] < piece[1]:
            pieces.append(piece)
        start, end = _trim(text, cut, end)
    if start < end:
        pieces.append((start, end))
    return pieces


def units(text: str, max_chars: int = MAX_CHARS) -> list[tuple[int, int]]:
    """(start, end) of every sentence or line, whitespace trimmed, none over max_chars."""
    out, prev = [], 0
    for m in [*_SEPARATOR.finditer(text), None]:
        stop = len(text) if m is None else m.start()
        start, end = _trim(text, prev, stop)
        if start < end:
            out.extend(_split_long(text, start, end, max_chars))
        if m is not None:
            prev = m.end()
    return out


def chunk_document(
    doc: Document, *, max_chars: int = MAX_CHARS, overlap_units: int = OVERLAP_UNITS
) -> list[Chunk]:
    if max_chars < 1 or overlap_units < 0:
        raise ValueError("need max_chars >= 1 and overlap_units >= 0")
    us = units(doc.text, max_chars)
    chunks, i = [], 0
    while i < len(us):
        j = i
        while j + 1 < len(us) and us[j + 1][1] - us[i][0] <= max_chars:
            j += 1
        start, end = us[i][0], us[j][1]
        # When the overlap unit can't take the next unit too, its window would sit inside the
        # previous chunk: skip it rather than count those words twice in BM25.
        if not chunks or end > chunks[-1].end:
            chunks.append(Chunk(doc.document_id, start, end, doc.text[start:end]))
        if j + 1 == len(us):
            break
        i = max(j + 1 - overlap_units, i + 1)
    return chunks


def chunk_case(
    case: PARequest, *, max_chars: int = MAX_CHARS, overlap_units: int = OVERLAP_UNITS
) -> list[Chunk]:
    """Every chunk of every document in this case, in document order. Never across cases."""
    return [
        c
        for doc in case.documents
        for c in chunk_document(doc, max_chars=max_chars, overlap_units=overlap_units)
    ]
