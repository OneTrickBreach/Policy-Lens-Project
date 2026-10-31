"""Lines are normalized before they join the text, so every recorded span quotes its line."""

import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st

from policylens.schemas import Document
from policylens.text import TextBuilder, normalize_line


@pytest.mark.parametrize(
    "raw, line",
    [
        ("  Fever  ", "Fever"),
        ("Chills\n\t and  fever", "Chills and fever"),
        ("a\xa0\xa0b", "a b"),  # non-breaking spaces are spaces
        ("a b c\x85d", "a b c d"),  # a Document refuses these
        ("﻿History of cancer", "History of cancer"),
        ("the patient’s “red-flag” condition — e.g.", "the patient’s “red-flag” condition — e.g."),
        ("café", "café"),  # NFC
        ("   ", ""),
    ],
)
def test_normalize_line(raw, line):
    assert normalize_line(raw) == line


def test_lines_paragraphs_and_empty_lines():
    b = TextBuilder()
    b.add("First line")
    b.add("second line")
    b.add("   ")  # dropped
    b.paragraph_break()
    b.add("")  # dropped; the break waits for the next real line
    b.add("New paragraph")
    assert b.text() == "First line\nsecond line\n\nNew paragraph"
    assert [ln.text for ln in b.lines] == ["First line", "second line", "New paragraph"]


def test_a_break_before_the_first_line_adds_nothing():
    b = TextBuilder()
    b.paragraph_break()
    b.add("Only")
    assert b.text() == "Only"


_RAW = st.text(
    alphabet=st.one_of(
        st.characters(blacklist_categories=("Cs", "Cc")),
        st.sampled_from([" ", "\t", "\n", "\r", "\xa0", " ", " ", "\x85", "﻿",
                         "’", "“", "”", "́", "𝔸", "😀"]),
    ),
    max_size=40,
)  # fmt: skip


@given(st.lists(st.tuples(_RAW, st.booleans()), max_size=30))
def test_every_line_span_quotes_its_line(items):
    b = TextBuilder()
    for raw, new_paragraph in items:
        if new_paragraph:
            b.paragraph_break()
        b.add(raw, {"i": 1})
    text = b.text()
    for line in b.lines:
        assert text[line.start : line.end] == line.text
        assert line.text and normalize_line(line.text) == line.text
    assert [ln.text for ln in b.lines] == [normalize_line(r) for r, _ in items if normalize_line(r)]
    assert "\n\n\n" not in text and not text.startswith("\n") and not text.endswith("\n")
    if text:
        assert unicodedata.is_normalized("NFC", text)
        Document.build(kind="policy", owner_id="t", text=text, source="test")  # accepted as is
