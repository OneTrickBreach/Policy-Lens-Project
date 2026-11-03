"""What code adds to the record after the notes (G3; docs/specs/record-extras.md): the weakness
exam result on about 70% of neuro-deficit cases, the onset citation under four weeks, their
rendering, and a rebuild that adds them and touches nothing else."""

import re
from dataclasses import replace
from datetime import timedelta

import pytest

from policylens.data.notes import order
from policylens.data.notes import record_extras as rx
from policylens.eval.wilson import wilson
from policylens.fhir import render
from policylens.schemas import Document
from policylens.verify.span import check_span
from tests.data.test_notes import _case
from tests.data.test_order import _generated, _old_format


def _facts(**kw):
    _, f = _case()
    return replace(f, **kw)


def _ids(pred, n=1):
    out = [f"lbp-{i:010x}" for i in range(5000) if pred(f"lbp-{i:010x}")]
    return out[:n]


# --- the weakness exam result ------------------------------------------------------------------


def test_about_seventy_percent_of_neuro_deficit_cases_get_the_exam_result():
    ids = [f"lbp-{i:010x}" for i in range(4000)]
    ci = wilson(sum(rx.exam_draw(c) for c in ids), len(ids))
    assert ci.low <= rx.QUALIFY_RATE <= ci.high
    f = _facts(red_flags=["neuro_deficit"])
    [won] = _ids(rx.exam_draw)
    [lost] = _ids(lambda c: not rx.exam_draw(c))
    assert rx.exam_resource(won, f, "") is not None and rx.exam_resource(lost, f, "") is None
    for flags in ([], ["cauda_equina"], ["cancer"]):
        assert rx.exam_resource(won, _facts(red_flags=flags), "") is None


def test_the_exam_result_renders_as_the_line_track_a_confirmed():
    f = _facts(red_flags=["neuro_deficit"])
    [cid] = _ids(lambda c: rx.exam_draw(c) and rx._h(c, "exam_side") % 2 == 0
                 and rx._h(c, "exam_grade") % 2 == 1)  # fmt: skip
    d = render.render_resource(rx.exam_resource(cid, f, ""), cid, f.requested_on)
    assert d.text.splitlines() == [
        "Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit.",
        f"Date: {f.requested_on.isoformat()}."]  # fmt: skip
    assert d.kind == "fhir_resource" and rx.is_exam_document(d)
    assert d.renderer_version == render.RENDERER_VERSION


@pytest.mark.parametrize(
    "note",
    [
        "He notes weakness in his lower extremities.",
        "Weakness in both legs.",
        "Bilateral lower limb weakness.",
    ],
)
def test_notes_that_speak_of_both_legs_make_it_bilateral(note):
    f = _facts(red_flags=["neuro_deficit"])
    [cid] = _ids(rx.exam_draw)
    assert rx.exam_resource(cid, f, note)["bodySite"]["text"] == "both lower limbs"
    assert rx.exam_resource(cid, f, "Weakness of the left leg.")["bodySite"]["text"] in rx.SIDES


def test_render_resource_refuses_what_the_renderer_doesnt_render():
    with pytest.raises(ValueError, match="isn't a rendered resource"):
        render.render_resource({"resourceType": "Observation", "id": "x",
                                "code": {"coding": [{"code": "nope"}]}}, "lbp-1",
                               _facts().requested_on)  # fmt: skip


# --- the onset citation ------------------------------------------------------------------------


def _onset_docs(f, older=None):
    docs = [Document.build(kind="fhir_resource", owner_id=f"lbp-1-Condition-{i}-r2",
                           text=f"Condition: Sciatica (SNOMED 23056005).\nOnset: {d}.\n"
                                f"Status: active.\n",
                           source=f"Condition/{i}", case_id="lbp-1", renderer_version="2")
            for i, d in enumerate([x for x in (older, f.onset) if x])]  # fmt: skip
    return docs


def test_symptoms_under_four_weeks_cite_the_episodes_onset_lines():
    f = _facts()
    f = replace(f, onset=f.requested_on - timedelta(days=20))
    docs = _onset_docs(f, older=f.requested_on - timedelta(days=900))  # an earlier episode
    ex = rx.extras("lbp-1", f, "", docs, "NOT_MET")
    [s] = ex.spans
    assert (s.concept, s.item, s.role) == ("CONS", "CONS-onset", "REFUTING")
    assert s.quote == f"Condition: Sciatica (SNOMED 23056005).\nOnset: {f.onset.isoformat()}."
    d = next(x for x in docs if x.document_id == s.document_id)
    assert check_span(d.span(s.start_char, s.end_char), docs) is None


def test_four_weeks_or_more_cite_nothing_and_a_mismatch_is_an_error():
    f = _facts()
    long = replace(f, onset=f.requested_on - timedelta(days=28))
    assert rx.extras("lbp-1", long, "", _onset_docs(long), "MET").spans == []
    short = replace(f, onset=f.requested_on - timedelta(days=10))
    with pytest.raises(ValueError, match="care is MET"):
        rx.extras("lbp-1", short, "", _onset_docs(short), "MET")
    with pytest.raises(ValueError, match="carries the episode's onset"):
        rx.extras("lbp-1", short, "", [], "NOT_MET")


# --- the rebuild adds them and touches nothing else -------------------------------------------


def test_the_rebuild_adds_the_exam_result_after_the_record_and_is_idempotent(monkeypatch):
    gc, f = _generated()
    case, rec = _old_format(gc)
    f = replace(f, red_flags=["neuro_deficit"])
    monkeypatch.setattr(rx, "exam_draw", lambda c: True)
    new_case, new_rec = order.rebuild_case(case, rec, f)
    kinds = [d["kind"] for d in new_case["documents"]]
    exam = [i for i, d in enumerate(new_case["documents"]) if d["source"].startswith(
        "Observation/strength-")]  # fmt: skip
    assert len(exam) == 1 and kinds[exam[0]] == "fhir_resource"
    assert all(k == "fhir_resource" for k in kinds[: exam[0]])
    assert [p["item"] for p in new_rec["planted"]].count("RF-exam") == 1
    assert order.check_rebuild(case, rec, new_case, new_rec) == []
    assert order.rebuild_case(new_case, new_rec, f) == (new_case, new_rec)
    # without the draw, a rebuild removes it again, and nothing else moves
    monkeypatch.setattr(rx, "exam_draw", lambda c: False)
    back_case, back_rec = order.rebuild_case(new_case, new_rec, f)
    assert not any(d["source"].startswith("Observation/strength-")
                   for d in back_case["documents"])  # fmt: skip
    assert "RF-exam" not in [p["item"] for p in back_rec["planted"]]
    assert order.check_rebuild(new_case, new_rec, back_case, back_rec) == []


def test_the_committed_dev_records_carry_the_extras():
    # exam results only on neuro-deficit cases, in the form Track A confirmed, and onset
    # citations only on cases whose care is planned NOT_MET (counts stay out: gold is blind)
    from policylens.data.notes import generate as g

    exam = onset = neuro = 0
    for p in ("train", "validation", "dev-test"):
        for r in g.read_records(g.record_path(p)):
            items = [x["item"] for x in r["planted"]]
            neuro += "neuro_deficit" in r["facts"]["red_flags"]
            exam += "RF-exam" in items
            onset += "CONS-onset" in items
            assert "RF-exam" not in items or "neuro_deficit" in r["facts"]["red_flags"]
            assert "CONS-onset" not in items or r["status"]["CONS"] == "NOT_MET"
            if "RF-exam" in items:
                q = next(x["quote"] for x in r["planted"] if x["item"] == "RF-exam")
                assert re.fullmatch(
                    r"Muscle strength, (left|right|both) lower limbs? \(exam\): "
                    r"[34]/5, worse than at the previous visit\.",
                    q,
                )
    assert 0 < exam <= neuro and onset > 0
    assert rx.COURSE == "worse than at the previous visit"  # as Track A confirmed


@pytest.mark.parametrize(("note", "side"), [
    ("He has weakness in the left leg.", "left lower limb"),
    ("Right ankle dorsiflexion strength is reduced.", "right lower limb"),
    ("Weakness of the left and right legs.", "both lower limbs"),
    ("Pain radiates down the left leg. He notes some weakness.", None),  # side of pain only
])  # fmt: skip
def test_the_exam_side_follows_the_side_the_notes_give_the_weakness(note, side):
    [cid] = _ids(lambda c: True)
    got = rx.exam_side(cid, note)
    assert got == side if side else got in rx.SIDES
