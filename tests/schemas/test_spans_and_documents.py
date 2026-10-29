"""SourceSpan and Document: offsets are code points into NFC, LF text (D-016)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from policylens.schemas import Document, SourceSpan, canonical_text, make_document_id, sha256_text
from tests.schemas.factories import note_doc, policy_doc

# Any text, including characters outside the BMP (emoji, CJK extension B), but no CR:
# stored text is LF-only.
texts = (
    st.text(
        alphabet=st.characters(exclude_categories=("Cs",), exclude_characters="\r"),
        min_size=1,
        max_size=200,
    )
    .map(canonical_text)
    .filter(bool)
)  # what a Document can store


@st.composite
def text_and_slice(draw):
    text = draw(texts.filter(lambda s: len(s) >= 1))
    start = draw(st.integers(0, len(text) - 1))
    end = draw(st.integers(start + 1, len(text)))
    return text, start, end


@given(text_and_slice())
def test_any_true_slice_is_a_valid_span_that_survives_json(case):
    text, start, end = case
    span = SourceSpan(document_id="note:c:0", start_char=start, end_char=end, quote=text[start:end])
    again = SourceSpan.model_validate_json(span.model_dump_json())
    assert again == span
    assert text[again.start_char : again.end_char] == again.quote


@given(text_and_slice())
def test_document_span_quotes_its_own_text(case):
    text, start, end = case
    doc = Document.build(kind="note", owner_id="c1", text=text, source="pt_note", case_id="c1")
    span = doc.span(start, end)
    assert doc.text[span.start_char : span.end_char] == span.quote
    assert span.document_id == doc.document_id


@given(text_and_slice(), st.integers(1, 5))
def test_a_quote_of_the_wrong_length_is_rejected(case, extra):
    text, start, end = case
    with pytest.raises(ValidationError):
        SourceSpan(
            document_id="d", start_char=start, end_char=end, quote=text[start:end] + "x" * extra
        )


@pytest.mark.parametrize(("start", "end"), [(5, 5), (6, 5), (-1, 3)])
def test_bad_offsets_are_rejected(start, end):
    with pytest.raises(ValidationError):
        SourceSpan(document_id="d", start_char=start, end_char=end, quote="x" * max(end - start, 0))


def test_spans_are_frozen():
    span = SourceSpan(document_id="d", start_char=0, end_char=1, quote="a")
    with pytest.raises(ValidationError):
        span.start_char = 1


def test_document_id_carries_the_text_hash():
    doc = note_doc()
    assert doc.document_id == make_document_id("note", "case-0001", doc.text)
    assert doc.document_id.endswith(sha256_text(doc.text)[:12])
    assert note_doc(text=doc.text + " More.").document_id != doc.document_id


def broken(**changes):
    fields = note_doc().model_dump() | changes
    with pytest.raises(ValidationError) as err:
        Document(**fields)
    return str(err.value)


def test_crlf_text_is_rejected():
    text = "line one\r\nline two"
    assert "LF" in broken(text=text, sha256=sha256_text(text))


def test_non_nfc_text_is_rejected():
    text = "cafe\u0301"  # e + combining acute: NFD, not NFC
    assert "NFC" in broken(text=text, sha256=sha256_text(text))


def test_hash_and_id_must_match_the_text():
    assert "sha256" in broken(sha256="0" * 64)
    assert "document_id" in broken(document_id="note:case-0001:000000000000")
    assert "document_id" in broken(document_id="fhir_resource:case-0001:" + note_doc().sha256[:12])


def test_only_policy_documents_have_no_case():
    assert "case_id" in broken(case_id=None)
    policy = policy_doc().model_dump()
    with pytest.raises(ValidationError):
        Document(**(policy | {"case_id": "case-0001"}))


def test_fhir_documents_need_a_renderer_version():
    text = "Procedure: physical therapy, 2026-09-01."
    with pytest.raises(ValidationError, match="renderer_version"):
        Document.build(
            kind="fhir_resource", owner_id="c1", text=text, source="Procedure/1", case_id="c1"
        )
    doc = Document.build(
        kind="fhir_resource",
        owner_id="c1",
        text=text,
        source="Procedure/1",
        case_id="c1",
        renderer_version="1.0",
    )
    assert doc.renderer_version == "1.0"


def test_span_outside_the_text_is_refused():
    doc = note_doc()
    with pytest.raises(ValueError):
        doc.span(0, len(doc.text) + 1)


def test_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        Document(**(note_doc().model_dump() | {"label": "MET"}))


# ---- Found by the independent review (Oct 28) ---------------------------------------------


@pytest.mark.parametrize("bad", [True, "0", 1.0])
def test_offsets_are_strictly_integers(bad):
    with pytest.raises(ValidationError):
        SourceSpan(document_id="d", start_char=bad, end_char=2, quote="ab"[: 2 - int(bad)] or "a")


@pytest.mark.parametrize("ch", ["\ufeff", "\u2028", "\u2029", "\x85"])
def test_characters_that_other_tools_rewrite_are_rejected(ch):
    text = ("\ufeff" if ch == "\ufeff" else "") + "one" + ("" if ch == "\ufeff" else ch) + "two"
    assert "D-016" in broken(text=text, sha256=sha256_text(text))


@given(st.text(alphabet=st.characters(exclude_categories=("Cs",)), min_size=1, max_size=200))
def test_canonical_text_always_makes_storable_text(raw):
    text = canonical_text(raw)
    if text:
        doc = Document.build(kind="note", owner_id="c1", text=text, source="pt", case_id="c1")
        assert doc.text == text
    assert canonical_text(text) == text  # idempotent
