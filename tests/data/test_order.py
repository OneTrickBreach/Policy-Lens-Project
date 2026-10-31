"""The imaging order (docs/specs/imaging-order.md): lines and statuses per state, omissions,
spans that pass stage 1, and the rebuild of committed cases that touches nothing else."""

import json
import math
import re
from dataclasses import replace
from datetime import date

import pytest

from policylens.data.notes import generate as g
from policylens.data.notes import order
from policylens.data.notes import templates as tpl
from policylens.eval.wilson import wilson
from policylens.schemas import Document, PARequest
from policylens.verify.span import check_span
from tests.data.test_notes import FakeClient, _answer, _assignment, _case, _plan

PRIOR = "Procedure: MRI of lumbar spine (SNOMED 241648005).\nDate: 2024-10-19.\n"


def _facts(**kw):
    _, f = _case()
    return replace(f, **kw)


def _record(prior=False, case_id="lbp-1"):
    docs = [Document.build(kind="fhir_resource", owner_id=f"{case_id}-Condition-x",
                           text="Condition: Sciatica (SNOMED 23056005).\n", source="Condition",
                           case_id=case_id, renderer_version="2")]  # fmt: skip
    if prior:
        docs.append(Document.build(kind="fhir_resource", owner_id=f"{case_id}-Procedure-p",
                                   text=PRIOR, source="Procedure", case_id=case_id,
                                   renderer_version="2"))  # fmt: skip
    return docs


def _kept(case_id):
    """A case ID whose omission draws are both 'keep'."""
    return not order.omit_draw(case_id, "IMG") and not order.omit_draw(case_id, "PURPOSE")


def _ids(pred, n=1):
    out = [f"lbp-{i:010x}" for i in range(5000) if pred(f"lbp-{i:010x}")]
    assert len(out) >= n
    return out[:n]


def _build(case_id, f, prior=False, tx="MET", variant="signed", notes="", rf="NOT_DOCUMENTED"):
    return order.build(case_id, f, tx_status=tx, variant=variant, notes_text=notes,
                       record_docs=_record(prior, case_id), rf_status=rf)  # fmt: skip


def _check(o, prior=False, case_id="lbp-1"):
    docs = [o.doc, *_record(prior, case_id)]
    for s in o.spans:
        d = next(x for x in docs if x.document_id == s.document_id)
        assert d.text[s.start_char : s.end_char] == s.quote
        assert check_span(d.span(s.start_char, s.end_char), docs) is None


def test_a_full_order_carries_every_line_and_span():
    [cid] = _ids(_kept)
    f = _facts(prior_mri=None, red_flags=[], treatment="surgery")
    o = _build(cid, f, tx="MET")
    lines = o.doc.text.splitlines()
    assert lines[0] == "Imaging order" and lines[3].startswith(
        ("Ordered by:", "Ordering provider:")
    )
    assert any(x.startswith("Clinical question:") and "surg" in x for x in lines)
    assert "Prior lumbar imaging: none." in lines
    assert o.status == {"PURPOSE": "MET", "IMG": "MET"} and o.omitted == []
    by = {(s.concept, s.role) for s in o.spans}
    assert by == {("ORD", "SUPPORTING"), ("PURPOSE", "SUPPORTING"), ("IMG", "SUPPORTING")}
    assert sum(s.concept == "ORD" for s in o.spans) == 2  # ordered-by and signature
    _check(o, case_id=cid)


@pytest.mark.parametrize(
    ("flags", "tx", "treatment", "radicular", "want"),
    [
        (["cauda_equina"], "NOT_DOCUMENTED", "none", True, r"cauda equina"),
        (["cancer"], "NOT_DOCUMENTED", "none", False, r"metasta"),
        (["trauma_osteoporosis"], "NOT_DOCUMENTED", "none", False, r"fracture"),
        ([], "MET", "injection", True, r"inject"),
        ([], "NOT_MET", "none", True, r"herniat"),
        ([], "NOT_MET", "none", False, r"degenerative disc"),
    ],
)
def test_the_clinical_question_follows_the_record_and_plan(flags, tx, treatment, radicular, want):
    f = _facts(red_flags=flags, treatment=treatment, radicular=radicular)
    for cid in _ids(lambda c: True, 6):  # every phrasing
        assert re.search(want, order.question(cid, f, tx), re.I)


def test_a_prior_mri_refutes_img_from_the_record_even_when_omitted():
    f = _facts(prior_mri=date(2024, 10, 19))
    [shown] = _ids(_kept)
    o = _build(shown, f, prior=True)
    assert o.status["IMG"] == "NOT_MET"
    assert "Prior lumbar imaging: MRI lumbar spine, October 2024." in o.doc.text
    img = [s for s in o.spans if s.concept == "IMG"]
    assert {s.role for s in img} == {"REFUTING"} and len(img) == 2  # order line and record line
    _check(o, prior=True, case_id=shown)
    [omit] = _ids(lambda c: order.omit_draw(c, "IMG"))
    o = _build(omit, f, prior=True)
    assert o.status["IMG"] == "NOT_MET" and "IMG" in o.omitted
    assert [s.quote for s in o.spans if s.concept == "IMG"] == [PRIOR.split("\n")[0]]


def test_the_record_and_the_facts_must_agree_on_a_prior_mri():
    with pytest.raises(ValueError, match="isn't in the rendered record"):
        _build("lbp-1", _facts(prior_mri=date(2024, 10, 19)), prior=False)
    with pytest.raises(ValueError, match="the facts don't"):
        _build("lbp-1", _facts(prior_mri=None), prior=True)


def test_omitted_lines_are_not_documented():
    f = _facts(prior_mri=None, red_flags=[])
    [cid] = _ids(lambda c: order.omit_draw(c, "IMG") and order.omit_draw(c, "PURPOSE"))
    o = _build(cid, f, tx="NOT_MET")
    assert o.status == {"PURPOSE": "NOT_DOCUMENTED", "IMG": "NOT_DOCUMENTED"}
    assert "Clinical question" not in o.doc.text and "Prior lumbar imaging" not in o.doc.text
    assert {s.concept for s in o.spans} == {"ORD"}


def test_a_note_that_settles_the_line_blocks_the_omission():
    f = _facts(prior_mri=None, red_flags=[])
    [cid] = _ids(lambda c: order.omit_draw(c, "IMG") and order.omit_draw(c, "PURPOSE"))
    notes = ("Referred to the spine clinic pending the results of a lumbar MRI. "
             "No prior lumbar imaging.")  # fmt: skip
    o = _build(cid, f, tx="NOT_MET", notes=notes)
    assert o.omitted == [] and o.status == {"PURPOSE": "MET", "IMG": "MET"}


def test_the_omission_rate_is_close_to_ten_percent_and_independent():
    ids = [f"lbp-{i:010x}" for i in range(4000)]
    img = [order.omit_draw(c, "IMG") for c in ids]
    pur = [order.omit_draw(c, "PURPOSE") for c in ids]
    for draws in (img, pur):
        ci = wilson(sum(draws), len(draws))
        assert ci.low <= order.OMIT_RATE <= ci.high
    both = sum(a and b for a, b in zip(img, pur, strict=True)) / len(ids)
    assert math.isclose(both, order.OMIT_RATE**2, abs_tol=0.006)


@pytest.mark.parametrize("variant", ["NM-ORD-01", "NM-ORD-02"])
def test_an_unsigned_order_keeps_no_supporting_ord_span(variant):
    o = _build("lbp-1", _facts(), variant=variant)
    ord_ = [s for s in o.spans if s.concept == "ORD"]
    assert [(s.role, s.injection, s.template_id) for s in ord_] == [("REFUTING", "NEAR_MISS",
                                                                     variant)]  # fmt: skip


def test_signature_wordings_vary_and_are_the_notes_v6_ones():
    f = _facts()
    sigs = {_build(c, f, variant="NM-ORD-01").spans[0].quote.replace(str(f.requested_on), "")
            for c in _ids(lambda c: True, 40)}  # fmt: skip
    assert len(sigs) >= 3
    # the same hash as notes-v6, so committed signature lines don't change in a rebuild
    cid = "lbp-0798becf04"
    old = order.SIGNATURES["signed"][int(__import__("hashlib").sha256(f"{cid}:order".encode())
                                         .hexdigest(), 16) % 3]  # fmt: skip
    assert old.format(d=f.requested_on) in _build(cid, f).doc.text


# --- generation and the rebuild --------------------------------------------------------------


def _generated():
    res, f = _case()
    a = _assignment()
    hard = {"hard": [], "near_miss": []}
    gc = g.generate_case(a, res, f, hard, client=FakeClient([_answer(_plan(a, res, f, hard), f)]))
    return gc, f


def test_generated_cases_carry_the_new_order_and_its_statuses():
    gc, _ = _generated()
    rec = gc.record
    assert {"IMG", "PURPOSE"} <= set(rec["status"]) and "order_omitted" in rec
    docs = {d.document_id: d for d in gc.case.documents}
    for p in rec["planted"]:
        assert docs[p["document_id"]].text[p["start_char"] : p["end_char"]] == p["quote"]
    orders = [d for d in gc.case.documents if d.source == "imaging_order"]
    assert len(orders) == 1 and "Ordered by" in orders[0].text


def _old_format(gc):
    """The same case as notes-v6 shipped it: the three-line order, ORD on the signature."""
    case = json.loads(gc.case.model_dump_json())
    rec = json.loads(json.dumps(gc.record))
    new = next(d for d in case["documents"] if d["source"] == "imaging_order")
    sig = new["text"].strip().split("\n")[-1]
    text = (
        f"Imaging order\nStudy: MRI lumbar spine without contrast.\nIndication: sciatica.\n{sig}\n"
    )
    old = Document.build(kind="note", owner_id=f"{case['case_id']}-order", text=text,
                         source="imaging_order", case_id=case["case_id"])  # fmt: skip
    case["documents"] = [json.loads(old.model_dump_json()) if d is new else d
                         for d in case["documents"]]  # fmt: skip
    start = text.index(sig)
    rec["planted"] = [p for p in rec["planted"] if p["concept"] not in ("ORD", "IMG", "PURPOSE")]
    rec["planted"].append({"concept": "ORD", "item": "P6", "role": "SUPPORTING",
                           "injection": "NONE", "template_id": None,
                           "document_id": old.document_id, "start_char": start,
                           "end_char": start + len(sig), "quote": sig})  # fmt: skip
    for k in ("IMG", "PURPOSE"):
        rec["status"].pop(k)
    rec.pop("order_omitted")
    rec.pop("order_screened")
    rec["planted"] = [p for p in rec["planted"] if p["item"] != "RF-screen"]
    return case, rec


def test_the_rebuild_changes_only_the_order_and_its_spans():
    gc, f = _generated()
    old_case, old_rec = _old_format(gc)
    new_case, new_rec = order.rebuild_case(old_case, old_rec, f)
    PARequest.model_validate(new_case)
    keep = [d for d in old_case["documents"] if d["source"] != "imaging_order"]
    assert [d for d in new_case["documents"] if d["source"] != "imaging_order"] == keep
    others = [p for p in old_rec["planted"] if p["concept"] != "ORD"]
    assert [
        p for p in new_rec["planted"] if p["concept"] not in ("ORD", "IMG", "PURPOSE")
    ] == others
    assert {k: v for k, v in new_rec["status"].items() if k not in ("IMG", "PURPOSE")} == old_rec[
        "status"
    ]
    # the rebuilt case is what generation now writes
    assert new_case["documents"] == json.loads(gc.case.model_dump_json())["documents"]
    docs = {d["document_id"]: d for d in new_case["documents"]}
    for p in new_rec["planted"]:
        assert docs[p["document_id"]]["text"][p["start_char"] : p["end_char"]] == p["quote"]


def test_a_rebuild_is_idempotent():
    gc, f = _generated()
    case, rec = order.rebuild_case(*_old_format(gc), f)
    again = order.rebuild_case(case, rec, f)
    assert again == (case, rec)


def test_no_template_is_named_in_an_order_line():
    # an order line must never realize a catalogued template's wording (taxonomy, distractors)
    every = [*order.ORDERED_BY, *[q for v in order.RED_FLAG_QUESTION.values() for q in v],
             *[q for v in order.TREATMENT_QUESTION.values() for q in v],
             *[q for v in order.DISC_QUESTION.values() for q in v]]  # fmt: skip
    for t in tpl.BY_ID.values():
        words = " ".join(re.findall(r"[a-z]+", t.pattern.lower()))
        for line in every:
            assert words not in " ".join(re.findall(r"[a-z]+", line.lower())), (t.id, line)


# --- the red-flag screen line (option A) ------------------------------------------------------


def test_the_screen_line_goes_on_most_screened_no_red_flag_cases_only():
    from policylens.labels import silver

    f = _facts(red_flags=[], prior_mri=None)
    [cid] = _ids(lambda c: order.screen_draw(c) and _kept(c))
    o = _build(cid, f, rf="NOT_MET")
    assert o.screened
    [span] = [s for s in o.spans if s.concept == "RF"]
    assert (span.role, span.injection, span.item) == ("REFUTING", "NONE", "RF-screen")
    assert span.quote in order.SCREEN_LINES and silver.WHOLE_GROUP.search(span.quote)
    _check(o, case_id=cid)
    # never on a red-flag case, nor one planned silent on red flags, nor a lost draw
    assert not _build(cid, _facts(red_flags=["cancer"], prior_mri=None), rf="MET").screened
    assert not _build(cid, f, rf="NOT_DOCUMENTED").screened
    [lost] = _ids(lambda c: not order.screen_draw(c))
    assert not _build(lost, f, rf="NOT_MET").screened


def test_every_screen_wording_is_a_whole_list_denial():
    from policylens.labels import silver

    assert all(silver.WHOLE_GROUP.search(x) for x in order.SCREEN_LINES)


def test_the_screen_rate_is_close_to_seventy_percent():
    ids = [f"lbp-{i:010x}" for i in range(4000)]
    ci = wilson(sum(order.screen_draw(c) for c in ids), len(ids))
    assert ci.low <= order.SCREEN_RATE <= ci.high
