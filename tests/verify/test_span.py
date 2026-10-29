"""Stage 1 accepts exactly the quotes that are verbatim at their offsets in this case."""

from datetime import date

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from policylens.schemas import (
    Document,
    EvidenceCandidate,
    GoldLabel,
    InjectionManifest,
    LabeledSpan,
    ManifestCriterion,
    PARequest,
    PlantedSpan,
    RejectedCandidate,
    canonical_text,
)
from policylens.verify.span import (
    check_label,
    check_manifest,
    check_span,
    check_tree,
    verify_candidate,
    verify_candidates,
)
from tests.schemas.factories import NOTE_TEXT, note_doc, policy_doc, tree

texts = (
    st.text(
        alphabet=st.characters(exclude_categories=("Cs",), exclude_characters="\r"),
        min_size=1,
        max_size=300,
    )
    .map(canonical_text)
    .filter(bool)
)  # what a Document can store


def doc_of(text: str, case_id: str = "case-0001") -> Document:
    return Document.build(kind="note", owner_id=case_id, text=text, source="pt", case_id=case_id)


def cand(doc: Document, quote: str, start=None, end=None, cid="C2", stance="SUPPORTS"):
    return EvidenceCandidate(
        criterion_id=cid,
        document_id=doc.document_id,
        quote=quote,
        start_char=start,
        end_char=end,
        stance=stance,
    )


def make_case(*docs: Document, case_id: str = "case-0001") -> PARequest:
    return PARequest(
        case_id=case_id,
        patient_id="patient-0001",
        pool="gold",
        split="dev",
        procedure="lumbar_spine_mri",
        requested_on=date(2026, 9, 30),
        documents=list(docs),
        generator={},
    )


@st.composite
def doc_and_slice(draw):
    text = draw(texts)
    start = draw(st.integers(0, len(text) - 1))
    end = draw(st.integers(start + 1, len(text)))
    return doc_of(text), start, end


@given(doc_and_slice())
def test_a_true_quote_at_its_offsets_is_verified_there(case):
    doc, start, end = case
    ev = verify_candidate(cand(doc, doc.text[start:end], start, end), [doc])
    assert not isinstance(ev, RejectedCandidate)
    assert (ev.span.start_char, ev.span.end_char) == (start, end)
    assert doc.text[ev.span.start_char : ev.span.end_char] == ev.span.quote
    assert ev.span_verified and ev.support_verdict == "UNCHECKED"


@given(doc_and_slice())
def test_a_true_quote_without_offsets_is_found_at_its_first_occurrence(case):
    doc, start, end = case
    quote = doc.text[start:end]
    ev = verify_candidate(cand(doc, quote), [doc])
    assert ev.span.start_char == doc.text.find(quote)
    assert doc.text[ev.span.start_char : ev.span.end_char] == quote


@given(doc_and_slice(), st.integers(1, 5))
def test_true_quote_at_wrong_offsets_is_an_offset_mismatch(case, shift):
    doc, start, end = case
    quote = doc.text[start:end]
    s, e = start + shift, end + shift
    assume(doc.text[s:e] != quote)
    result = verify_candidate(cand(doc, quote, s, e), [doc])
    assert isinstance(result, RejectedCandidate) and result.reason == "offset_mismatch"


@given(texts, st.text(min_size=1, max_size=20))
def test_a_quote_that_is_not_in_the_text_is_not_found(text, quote):
    doc = doc_of(text)
    assume(quote not in doc.text)
    for start, end in ((None, None), (0, len(quote))):
        result = verify_candidate(cand(doc, quote, start, end), [doc])
        assert isinstance(result, RejectedCandidate) and result.reason == "not_found"


@given(st.lists(doc_and_slice(), min_size=1, max_size=4), st.data())
def test_everything_stage_1_accepts_quotes_its_own_case(slices, data):
    docs = {d.document_id: d for d, _, _ in slices}
    other = doc_of(NOTE_TEXT, case_id="case-0002")
    candidates = []
    for doc, start, end in slices:
        quote = doc.text[start:end]
        offsets = data.draw(st.sampled_from([(start, end), (None, None), (start, end + 1)]))
        candidates.append(cand(doc, quote, *offsets))
    candidates.append(cand(other, NOTE_TEXT[:10]))
    evidence, rejected = verify_candidates(candidates, make_case(*docs.values()))
    assert len(evidence) + len(rejected) == len(candidates)
    for ev in evidence:
        doc = docs[ev.span.document_id]
        assert doc.text[ev.span.start_char : ev.span.end_char] == ev.span.quote
    assert rejected[-1].reason == "wrong_case"
    # And it accepts exactly what it should (review: the test passed if it accepted nothing).
    expected, seen = 0, set()
    for c in candidates[:-1]:
        text = docs[c.document_id].text
        if c.start_char is None:
            start = text.find(c.quote)
        elif text[c.start_char : c.end_char] == c.quote and c.end_char - c.start_char == len(
            c.quote
        ):
            start = c.start_char
        else:
            continue
        identity = (c.document_id, start, len(c.quote))
        expected += identity not in seen
        seen.add(identity)
    assert len(evidence) == expected


def test_another_patients_document_is_the_wrong_case():
    mine, theirs = note_doc("case-0001"), note_doc("case-0002", text=NOTE_TEXT + " Other.")
    quote = theirs.text[:20]
    result = verify_candidates([cand(theirs, quote, 0, 20)], make_case(mine))[1][0]
    assert result.reason == "wrong_case"


def test_matching_is_exact():
    doc = note_doc()
    for near in ("patient completed six weeks", "Patient  completed", "completed 6 weeks"):
        assert near not in doc.text
        assert verify_candidate(cand(doc, near), [doc]).reason == "not_found"


def test_offsets_past_the_end_are_not_rescued_by_slicing():
    # Found by hypothesis: text[0:2] of a one-character text is that character.
    doc = doc_of("0")
    assert verify_candidate(cand(doc, "0", 0, 2), [doc]).reason == "offset_mismatch"
    assert verify_candidate(cand(doc, "0", 0, 1), [doc]).span.quote == "0"


def test_repeats_are_duplicates_but_other_stances_or_criteria_are_not():
    doc = note_doc()
    q = "six weeks of physical therapy"
    candidates = [
        cand(doc, q),
        cand(doc, q),
        cand(doc, q, stance="REFUTES"),
        cand(doc, q, cid="C3"),
    ]
    evidence, rejected = verify_candidates(candidates, make_case(doc))
    assert len(evidence) == 3
    assert [r.reason for r in rejected] == ["duplicate"]


def test_an_empty_quote_or_half_given_offsets_are_rejected():
    doc = note_doc()
    assert verify_candidate(cand(doc, ""), [doc]).reason == "not_found"
    assert verify_candidate(cand(doc, "Patient", 0, None), [doc]).reason == "offset_mismatch"


def test_check_span_reasons():
    doc = note_doc()
    good = doc.span(0, 7)
    assert check_span(good, [doc]) is None
    assert check_span(good.model_copy(update={"start_char": 1, "end_char": 8}), [doc]) == (
        "offset_mismatch"
    )
    assert check_span(good, [policy_doc()]) == "wrong_case"


def test_check_tree_passes_a_good_tree_and_names_a_bad_node():
    t, policy = tree(), policy_doc()
    assert check_tree(t, policy) == {}
    data = t.model_dump()
    data["root"]["children"][0]["policy_source"] |= {"start_char": 0, "end_char": 9}
    assert check_tree(type(t).model_validate(data), policy) == {"C1.red_flag": "offset_mismatch"}


def test_check_manifest_and_label_catch_spans_that_moved():
    doc = note_doc()
    case = make_case(doc)
    good, moved = doc.span(0, 7), doc.span(0, 7).model_copy(update={"start_char": 2, "end_char": 9})
    planted = [
        PlantedSpan(span=s, role="SUPPORTING", injection="NONE", template_id=None)
        for s in (good, moved)
    ]
    manifest = InjectionManifest(
        case_id=case.case_id,
        generator_model="g",
        prompt_version="v1",
        seed=1,
        criteria=[ManifestCriterion(criterion_id="C2", intended_status="MET", planted=planted)],
    )
    # The moved quote occurs elsewhere in the text, so it is an offset mismatch.
    assert check_manifest(manifest, case) == [("C2", "offset_mismatch")]
    label = GoldLabel(
        case_id=case.case_id,
        criterion_id="C2",
        status="MET",
        evidence=[LabeledSpan(span=good, stance="SUPPORTS", support="ENTAILED")],
        annotator="a",
        labeled_on=date(2026, 10, 28),
    )
    assert check_label(label, case) == []
    with pytest.raises(ValueError):
        check_label(label.model_copy(update={"case_id": "case-0002"}), case)
