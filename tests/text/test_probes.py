"""A12.1's probes on hand-written documents only, never real case text (D-063)."""

import re
from collections import Counter
from datetime import date

import pytest

from policylens.schemas import Document, GoldLabel, PARequest
from policylens.schemas.labels import LabeledSpan
from policylens.text import probes
from policylens.text.edits import EditMap, Keep, Unmappable

CID = "lbp-probe00001"
VISIT = (
    "History of Present Illness\n"
    "Patient reports low back pain that began on 2026-01-05, severity 6/10, worse when standing.\n"
    "\n"
    "Past Medical History\n"
    "Knee surgery (2019)\n"
    "Lumbar spine imaging (2024)\n"
    "\n"
    "Review of Systems\n"
    "Patient denies fever, weight loss, or bladder changes.\n"
    "\n"
    "Assessment and Plan\n"
    "Completed six weeks of physical therapy without improvement. Lumbar MRI ordered.\n"
)
PT = (
    "Physical Therapy Progress Note\n"
    "\n"
    "Subjective: Patient attended twelve sessions and continues the home exercise program.\n"
    "\n"
    "Plan: Discharge from physical therapy today.\n"
)
ORDER = "Imaging requisition\nExam: MRI L-spine without contrast. Question to be answered: x.\n"
CARE = "Completed six weeks of physical therapy without improvement."
IMAGING = "Lumbar spine imaging (2024)"
PLAN = "Plan: Discharge from physical therapy today."


def _case() -> PARequest:
    docs = [Document.build(kind="note", owner_id=f"{CID}-note-visit", text=VISIT,
                           source="pcp_visit", case_id=CID),
            Document.build(kind="note", owner_id=f"{CID}-note-pt", text=PT,
                           source="pt_progress_note", case_id=CID),
            Document.build(kind="note", owner_id=f"{CID}-order", text=ORDER,
                           source="imaging_order", case_id=CID),
            Document.build(kind="fhir_resource", owner_id=f"{CID}-Patient-1",
                           text="Patient: 70-year-old female.\n", source="Patient/1",
                           case_id=CID, renderer_version="2")]  # fmt: skip
    return PARequest(case_id=CID, patient_id="p-probe", pool="gold", split="dev",
                     procedure="lumbar_spine_mri", requested_on=date(2026, 3, 1), documents=docs,
                     generator={"model": "m", "prompt_version": "notes-v6"})  # fmt: skip


def _label(case: PARequest, criterion: str, doc_index: int, quote: str) -> GoldLabel:
    doc = case.documents[doc_index]
    s = doc.text.index(quote)
    span = LabeledSpan(span=doc.span(s, s + len(quote)), stance="SUPPORTS", support="ENTAILED")
    return GoldLabel(case_id=case.case_id, criterion_id=criterion, status="MET", evidence=[span],
                     annotator="tester", labeled_on=date(2026, 12, 1))  # fmt: skip


def _labels(case):
    return [_label(case, "C2.conservative_mgmt", 0, CARE),
            _label(case, "C12.first_lumbar_mri", 0, IMAGING),
            _label(case, "C15.aggressive_treatment", 1, PLAN)]  # fmt: skip


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9]+", text)


def test_null_adds_one_newline_and_nothing_else():
    m = probes.edit("null-v1", VISIT, "k")
    assert m.new == VISIT + "\n"


def test_typos_keep_first_and_last_letters_digits_and_short_words(monkeypatch):
    monkeypatch.setattr(probes, "TYPO_RATE", 1.0)  # every eligible word
    counts = Counter()
    m = probes.edit("typos-v1", VISIT, "k", counts)
    old, new = _words(VISIT), _words(m.new)
    assert len(old) == len(new)
    changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
    assert changed and counts["words_eligible"] == sum(len(w) >= 5 and w.isalpha() for w in old)
    for a, b in changed:
        assert len(a) >= 5 and a.isalpha()
        assert (a[0], a[-1]) == (b[0], b[-1]) and abs(len(a) - len(b)) <= 1
    assert re.findall(r"\d+", m.new) == re.findall(r"\d+", VISIT)
    assert sum(counts[f"typos_{k}"] for k in probes.TYPO_KINDS) == len(changed)


def test_the_same_key_gives_the_same_edit():
    for probe in probes.PROBES:
        assert probes.edit(probe, VISIT, "k").new == probes.edit(probe, VISIT, "k").new


def test_reformat_changes_layout_only():
    counts = Counter()
    new = probes.edit("reformat-v1", VISIT, "k", counts).new
    assert _words(new) == _words(VISIT)
    assert "\n\n" not in new
    assert "Past Medical History: Knee surgery (2019); Lumbar spine imaging (2024)\n" in new
    assert "Assessment and Plan: Completed six weeks" in new
    pt = probes.edit("reformat-v1", PT, "k", counts).new
    assert "Subjective\nPatient attended" in pt and "Plan\nDischarge" in pt
    assert counts["headers_inlined"] == 4 and counts["headers_split"] == 2
    assert counts["lists_joined"] == 1


def test_reorder_moves_whole_sections_and_keeps_a_title_first():
    new = probes.edit("reorder-v1", VISIT, "k").new
    assert sorted(new.rstrip("\n").split("\n\n")) == sorted(VISIT.rstrip("\n").split("\n\n"))
    assert new != VISIT and new.endswith("\n")
    pt = probes.edit("reorder-v1", PT, "k").new
    assert pt.startswith("Physical Therapy Progress Note\n\nPlan: Discharge")


def test_a_case_changes_only_its_clinical_notes_and_names_its_probe():
    case = _case()
    for probe in probes.PROBES:
        new, moved = probes.perturb_case(case, probe)
        assert new.generator == {**case.generator, "probe": probe}
        assert [d.document_id for d in new.documents[2:]] == [
            d.document_id for d in case.documents[2:]]  # fmt: skip
        for old_id, (doc, m) in moved.items():
            assert doc.document_id != old_id and doc.text == m.new
            assert old_id in {d.document_id for d in case.documents[:2]}


def test_a_note_from_an_unknown_source_is_refused():
    case = _case()
    data = case.model_dump(mode="json")
    odd = Document.build(kind="note", owner_id=f"{CID}-fax", text="Faxed page.\n",
                         source="fax", case_id=CID)  # fmt: skip
    data["documents"].append(odd.model_dump(mode="json"))
    with pytest.raises(ValueError, match="no probe is defined"):
        probes.perturb_case(PARequest.model_validate(data), "typos-v1")


@pytest.mark.parametrize("probe", sorted(probes.PROBES))
def test_labels_are_carried_with_their_statuses_and_quote_their_new_text(probe, monkeypatch):
    monkeypatch.setattr(probes, "TYPO_RATE", 1.0)
    case = _case()
    new, moved = probes.perturb_case(case, probe)
    counts = Counter()
    carried = probes.carry_labels(_labels(case), moved, counts)
    docs = {d.document_id: d for d in new.documents}
    for old, g in zip(_labels(case), carried, strict=True):
        assert (g.case_id, g.criterion_id, g.status) == (old.case_id, old.criterion_id, old.status)
        for e in g.evidence:
            doc = docs[e.span.document_id]
            assert doc.text[e.span.start_char : e.span.end_char] == e.span.quote
    assert counts["spans_carried"] == 3
    if probe == "reformat-v1":
        assert carried[2].evidence[0].span.quote == "Plan\nDischarge from physical therapy today."


def test_a_span_that_cant_be_carried_is_refused_by_its_ids_only():
    case = _case()
    old = case.documents[0]
    s = VISIT.index(IMAGING)
    m = EditMap.build(VISIT, [Keep(0, s), Keep(s + 1, len(VISIT))])  # its first letter dropped
    new = Document.build(kind="note", owner_id=f"{CID}-note-visit", text=m.new,
                         source="pcp_visit", case_id=CID)  # fmt: skip
    label = _label(case, "C12.first_lumbar_mri", 0, IMAGING)
    with pytest.raises(
        Unmappable, match=r"1 label spans can't be carried: lbp-probe00001 C12"
    ) as e:
        probes.carry_labels([label], {old.document_id: (new, m)})
    assert "Lumbar" not in str(e.value)  # IDs and offsets, never chart text


def test_a_label_that_doesnt_quote_its_document_is_refused():
    case = _case()
    _, moved = probes.perturb_case(case, "null-v1")
    g = _label(case, "C2.conservative_mgmt", 0, CARE)
    data = g.model_dump(mode="json")
    span = data["evidence"][0]["span"]
    span["start_char"] += 1
    span["end_char"] += 1  # the quote no longer sits at its offsets
    with pytest.raises(ValueError, match="doesn't quote"):
        probes.carry_labels([GoldLabel.model_validate(data)], moved)
