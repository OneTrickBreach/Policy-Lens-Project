"""The onset-date check (D-042): code reads a dated onset against the request date."""

from datetime import date

import pytest

from policylens.schemas import Document, Evidence
from policylens.verify.support import ONSET_CHECK, premise_for, verify_support
from policylens.verify.temporal import onset_dates, too_recent
from tests.fixtures import pipeline as fx
from tests.verify.test_support import FakeNLI

REQUESTED = date(2026, 10, 1)  # the fixture cases' request date


def condition(name: str, onset: str) -> Document:
    text = f"Condition: {name} (SNOMED 279039007).\nOnset: {onset}.\nStatus: active."
    return Document.build(kind="fhir_resource", owner_id=f"Condition/{name}-{onset}", text=text,
                          source="ehr", case_id="x", renderer_version="fhir-text-v1")  # fmt: skip


def note(text: str) -> Document:
    return Document.build(kind="note", owner_id=f"n-{hash(text)}", text=text, source="pcp_visit",
                          case_id="x")  # fmt: skip


def span(doc: Document, quote: str):
    start = doc.text.index(quote)
    return doc.span(start, start + len(quote))


@pytest.mark.parametrize(
    ("onset", "recent"),
    [
        ("2026-09-20", True),  # 11 days
        ("2026-09-04", True),  # 27 days
        ("2026-09-03", False),  # 28 days: four weeks, so the rule doesn't refute
        ("2026-06-01", False),
        ("2026-10-05", False),  # after the request: a typo, never "recent"
    ],
)
def test_a_coded_episode_onset_is_read_against_the_request_date(onset, recent):
    doc = condition("Low back pain", onset)
    assert too_recent(span(doc, f"Onset: {onset}."), doc, REQUESTED) is recent


def test_another_conditions_onset_never_counts():
    doc = condition("Influenza", "2026-09-20")
    assert onset_dates(span(doc, "Onset: 2026-09-20."), doc) == []


def test_the_date_must_be_in_the_cited_text():
    doc = condition("Sciatica", "2026-09-20")
    assert onset_dates(span(doc, "Status: active."), doc) == []
    assert onset_dates(span(doc, "2026-09-20"), doc) == [date(2026, 9, 20)]


@pytest.mark.parametrize(
    ("text", "quote", "found"),
    [
        ("Low back pain that began on September 20, 2026. Worse with sitting.",
         "Low back pain that began on September 20, 2026.", [date(2026, 9, 20)]),
        ("Sciatica started 9/20/2026 after lifting.", "Sciatica started 9/20/2026",
         [date(2026, 9, 20)]),
        ("Onset of back pain: Sept. 20th, 2026.", "Onset of back pain: Sept. 20th, 2026.",
         [date(2026, 9, 20)]),
        # A care start or another symptom is not the episode's onset.
        ("Started physical therapy on 2026-09-20.", "Started physical therapy on 2026-09-20.",
         []),
        ("Fever began on 2026-09-20.", "Fever began on 2026-09-20.", []),
        # The episode and the date in different sentences.
        ("Back pain is chronic. Labs drawn 2026-09-20.", "Labs drawn 2026-09-20.", []),
        ("Low back pain began 2026-02-30.", "Low back pain began 2026-02-30.", []),  # no such day
    ],
)  # fmt: skip
def test_a_narrative_onset_needs_the_episode_and_its_start_in_one_sentence(text, quote, found):
    doc = note(text)
    assert onset_dates(span(doc, quote), doc) == found


def verified(doc, quote, criterion, stance):
    return Evidence(criterion_id=criterion, span=span(doc, quote), stance=stance,
                    span_verified=True, support_verdict="UNCHECKED", support_score=None,
                    verifier=None)  # fmt: skip


def test_stage_2_reads_a_recent_onset_by_code_and_the_rest_by_the_model():
    recent, old = condition("Low back pain", "2026-09-20"), condition("Sciatica", "2026-01-05")
    case = fx.cases()[0].model_copy(update={"documents": [recent, old]})
    ev = [
        verified(recent, "Onset: 2026-09-20.", fx.CONSERVATIVE, "REFUTES"),
        verified(recent, "Onset: 2026-09-20.", fx.CONSERVATIVE, "SUPPORTS"),
        verified(old, "Onset: 2026-01-05.", fx.CONSERVATIVE, "SUPPORTS"),  # settles nothing
        verified(recent, "Onset: 2026-09-20.", fx.RADICULAR, "REFUTES"),  # not temporal
    ]
    nli = FakeNLI()
    out = verify_support(ev, fx.TREE, case, nli)
    assert [(e.support_verdict, e.support_score, e.verifier) for e in out[:2]] == [
        ("ENTAILED", 1.0, ONSET_CHECK), ("CONTRADICTED", 0.0, ONSET_CHECK)
    ]  # fmt: skip
    assert [e.verifier for e in out[2:]] == ["fake-nli@0"] * 2
    assert len(nli.batches[0]) == 2  # only the two the code didn't settle went to the model
    assert out[0].qualifies and not out[1].qualifies


def test_neighbors_widen_the_premise_by_whole_sentences():
    doc = note("One. Two weeks of PT. Three. Four.")
    s = span(doc, "Two weeks of PT.")
    assert premise_for(s, doc) == "Two weeks of PT."
    assert premise_for(s, doc, neighbors=1) == "One. Two weeks of PT. Three."
    assert premise_for(s, doc, neighbors=5) == doc.text
    assert len(premise_for(s, note("x " * 2000 + "Two weeks of PT." + " y" * 2000),
                           neighbors=1)) <= 1200  # fmt: skip
