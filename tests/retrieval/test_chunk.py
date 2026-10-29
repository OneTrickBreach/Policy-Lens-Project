"""Chunks keep their offsets and cover every word, for any text a Document can hold."""

from hypothesis import given, settings
from hypothesis import strategies as st

from policylens.retrieval import chunk_case, chunk_document, chunker_version
from policylens.retrieval.chunk import units
from tests.verify.test_span import doc_of, make_case, texts

# Note-shaped text: words, sentence ends, line breaks, runs of spaces.
note_like = st.lists(
    st.sampled_from(
        [
            "Pt",
            "denies",
            "pain.",
            "PT",
            "x6",
            "weeks.",
            "Dr.",
            "Lee",
            "noted",
            "4",
            "\n",
            "\n\n",
            "  ",
            "radiculopathy!",
            "Why?",
            "(see",
            "MRI)",
            "\t",
            "e.g.",
        ]
    ),  # fmt: skip
    min_size=1,
    max_size=120,
).map(" ".join)


def check(doc, chunks, max_chars):
    text = doc.text
    for c in chunks:
        assert 0 <= c.start < c.end <= len(text)
        assert c.text == text[c.start : c.end]
        assert len(c.text) <= max_chars
        assert not c.text[0].isspace() and not c.text[-1].isspace()
        assert c.document_id == doc.document_id
    starts, ends = [c.start for c in chunks], [c.end for c in chunks]
    assert starts == sorted(set(starts))  # always moves forward
    assert ends == sorted(set(ends))  # so no chunk sits inside another
    covered = set()
    for c in chunks:
        covered.update(range(c.start, c.end))
    assert all(i in covered for i, ch in enumerate(text) if not ch.isspace())


@settings(max_examples=300)
@given(st.one_of(texts, note_like.filter(str.strip)), st.integers(1, 120), st.integers(0, 2))
def test_chunks_keep_offsets_and_cover_every_non_space(text, max_chars, overlap):
    doc = doc_of(text)
    check(doc, chunk_document(doc, max_chars=max_chars, overlap_units=overlap), max_chars)


@given(st.one_of(texts, note_like.filter(str.strip)))
def test_the_default_settings_too(text):
    doc = doc_of(text)
    check(doc, chunk_document(doc), 600)


def test_units_are_sentences_and_lines():
    text = "Pt reports low back pain. Denies saddle anesthesia.\nPT x6 weeks!  Plan: MRI?"
    got = [text[s:e] for s, e in units(text)]
    assert got == [
        "Pt reports low back pain.",
        "Denies saddle anesthesia.",
        "PT x6 weeks!",
        "Plan: MRI?",
    ]


def test_an_abbreviation_before_lowercase_does_not_split():
    text = "Seen by Dr. Lee, e.g. for pain. Next visit in 2 weeks."
    assert [text[s:e] for s, e in units(text)] == [
        "Seen by Dr.",
        "Lee, e.g. for pain.",
        "Next visit in 2 weeks.",
    ]


def test_units_pack_into_windows_that_overlap_by_one():
    text = "Aaa aaa. Bbb bbb. Ccc ccc. Ddd ddd."
    doc = doc_of(text)
    got = [c.text for c in chunk_document(doc, max_chars=17, overlap_units=1)]
    assert got == ["Aaa aaa. Bbb bbb.", "Bbb bbb. Ccc ccc.", "Ccc ccc. Ddd ddd."]
    assert [c.text for c in chunk_document(doc, max_chars=17, overlap_units=0)] == [
        "Aaa aaa. Bbb bbb.",
        "Ccc ccc. Ddd ddd.",
    ]


def test_an_overlap_unit_with_no_room_is_not_a_chunk_of_its_own():
    # Review: units of 300, 250 and 500 characters gave (0,551), (301,551), (552,1052).
    text = "A" * 299 + ". " + "B" * 249 + ". " + "C" * 499 + "."
    doc = doc_of(text)
    spans = [(c.start, c.end) for c in chunk_document(doc, max_chars=600, overlap_units=1)]
    assert spans == [(0, 551), (552, 1052)]


def test_a_long_line_is_cut_at_whitespace():
    text = "word " * 30  # 150 characters, no sentence end
    doc = doc_of(text.strip())
    chunks = chunk_document(doc, max_chars=24, overlap_units=0)
    assert all(c.text.split() == ["word"] * len(c.text.split()) for c in chunks)
    assert sum(len(c.text.split()) for c in chunks) == 30


def test_a_case_is_chunked_per_document_in_order():
    a, b = doc_of("First note. It has two sentences."), doc_of("Second note.\nPT x6 weeks.")
    chunks = chunk_case(make_case(a, b))
    assert [c.document_id for c in chunks][0] == a.document_id
    assert {c.document_id for c in chunks} == {a.document_id, b.document_id}
    assert chunks[-1].text.endswith("PT x6 weeks.")


def test_the_version_names_the_settings():
    assert chunker_version() == "chunk-v1-600-1"
    assert chunker_version(200, 0) == "chunk-v1-200-0"
