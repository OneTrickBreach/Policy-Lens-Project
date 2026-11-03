"""The imaging order (docs/specs/imaging-order.md): lines and statuses per state, omissions,
the partition wording banks and layouts (G1), spans that pass stage 1, and the rebuild of
committed cases that touches nothing else, the person-run holdout rebuild among them."""

import json
import math
import random
import re
from dataclasses import replace
from datetime import date

import pytest

from policylens.data import cases as case_io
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


def _build(case_id, f, prior=False, tx="MET", variant="signed", notes="", partition="dev-test",
           rf="NOT_DOCUMENTED"):  # fmt: skip
    return order.build(case_id, partition, f, tx_status=tx, variant=variant, notes_text=notes,
                       record_docs=_record(prior, case_id), rf_status=rf)  # fmt: skip


def _bank(slot, partition="dev-test"):
    return order.BANKS[slot][order.bank(partition)]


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
    assert lines[0] in _bank("header")
    assert lines[-1] in {w.format(d=f.requested_on) for w in _bank("sig:signed")}
    text = o.doc.text
    assert any(w in text for w in _bank("ordered_by")) and any(w in text for w in _bank("study"))
    [q] = [s.quote for s in o.spans if s.concept == "PURPOSE"]
    assert "surg" in q and q.startswith(_bank("question_label") + _bank("question_lead"))
    assert any(w in text for w in _bank("img:none"))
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
    for partition in ("validation", "dev-test"):
        for cid in _ids(lambda c: True, 24):  # every phrasing, in both banks
            assert re.search(want, order.question(cid, partition, f, tx), re.I)


def test_a_prior_mri_refutes_img_from_the_record_even_when_omitted():
    f = _facts(prior_mri=date(2024, 10, 19))
    [shown] = _ids(_kept)
    o = _build(shown, f, prior=True)
    assert o.status["IMG"] == "NOT_MET"
    img = [s for s in o.spans if s.concept == "IMG"]
    lines = {w.format(d=f.prior_mri) for w in _bank("img:prior")}
    assert sum(s.quote in lines for s in img) == 1
    assert all("2024" in x and re.search(r"Oct", x) for x in lines)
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
    words = order.WORDINGS
    assert not any(w in o.doc.text for w in words["question_label"] + words["question_lead"])
    assert not any(w in o.doc.text for w in words["img:none"])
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


def test_signature_wordings_vary_and_carry_the_date_when_signed():
    f = _facts()
    for variant in ("signed", "NM-ORD-01"):
        sigs = {[s for s in _build(c, f, variant=variant).spans if s.item == "ORD-sig"][0].quote
                for c in _ids(lambda c: True, 60)}  # fmt: skip
        assert len(sigs) == len(_bank(f"sig:{variant}"))
    for w in order.WORDINGS["sig:signed"]:
        assert str(f.requested_on.year) in w.format(d=f.requested_on)
    for w in order.WORDINGS["sig:NM-ORD-02"]:
        assert "{d" not in w  # signed but undated: no date to fill


# --- the wording banks and the layout (G1) ----------------------------------------------------


def test_every_value_is_one_list_dealt_in_half_into_two_disjoint_banks():
    for slot, words in order.WORDINGS.items():
        a, b = order.BANKS[slot]["A"], order.BANKS[slot]["B"]
        assert len(words) % 2 == 0 and len(set(words)) == len(words), slot
        assert len(a) == len(b) == len(words) // 2 and not set(a) & set(b), slot
        assert sorted(a + b) == sorted(words), slot
        shuffled = list(words)
        random.Random(slot).shuffle(shuffled)
        assert order.deal(slot, tuple(shuffled)) == order.BANKS[slot]  # seeded, not by position


def test_tuning_partitions_use_bank_a_and_scored_partitions_bank_b():
    assert {p: order.bank(p) for p in order.BANK_OF} == {
        "train": "A", "validation": "A", "dev-test": "B", "holdout": "B"}  # fmt: skip
    with pytest.raises(ValueError):
        order.bank("spare")
    f = _facts(prior_mri=None, red_flags=[], treatment="surgery")
    plain = [s for s, w in order.WORDINGS.items() if not any("{" in x for x in w)]
    for partition, other in (("validation", "B"), ("train", "B"), ("dev-test", "A"),
                             ("holdout", "A")):  # fmt: skip
        for cid in _ids(lambda c: True, 40):
            text = _build(cid, f, partition=partition).doc.text
            for slot in plain:
                for w in order.BANKS[slot][other]:
                    assert w not in text, (partition, slot, w)


def test_both_banks_get_the_same_layouts_omissions_and_statuses():
    # The bank changes the words only: the same case in a tuning and a scored partition gets
    # the same layout, field order, omissions, statuses and span concepts.
    f = _facts(prior_mri=None, red_flags=[], treatment="injection")
    for cid in _ids(lambda c: True, 200):
        a, b = _build(cid, f, partition="validation"), _build(cid, f, partition="dev-test")
        assert (a.layout, a.omitted, a.status) == (b.layout, b.omitted, b.status)
        assert [(s.concept, s.role) for s in a.spans] == [(s.concept, s.role) for s in b.spans]
        assert len(a.doc.text.splitlines()) == len(b.doc.text.splitlines())


def test_the_prose_rate_is_close_to_thirty_percent_and_every_field_order_is_used():
    ids = [f"lbp-{i:010x}" for i in range(4000)]
    draws = [order.layout(c) for c in ids]
    ci = wilson(sum(style == "prose" for style, _ in draws), len(ids))
    assert ci.low <= order.PROSE_RATE <= ci.high
    assert {o for _, o in draws} == set(order.LINE_ORDERS)
    for line_order in order.LINE_ORDERS:
        assert sorted(line_order) == sorted(order.LINE_ORDERS[0])


@pytest.mark.parametrize("style", ["form", "prose"])
def test_both_layouts_keep_header_first_signature_last_and_spans_that_pass_stage_1(style):
    f = _facts(prior_mri=date(2024, 10, 19))
    [cid] = _ids(lambda c: _kept(c) and order.layout(c)[0] == style)
    o = _build(cid, f, prior=True)
    lines = o.doc.text.splitlines()
    assert o.layout == style and len(lines) == (7 if style == "form" else 3)
    assert lines[0] in _bank("header")
    assert lines[-1] in {w.format(d=f.requested_on) for w in _bank("sig:signed")}
    _check(o, prior=True, case_id=cid)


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
    assert len(orders) == 1 and any(w in orders[0].text for w in order.WORDINGS["ordered_by"])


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
    rec.pop("order_layout")
    rec.pop("order_screened")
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
    every = [w for slot, ws in order.WORDINGS.items() if not slot.startswith("sig:NM-")
             for w in ws]  # fmt: skip
    for t in tpl.BY_ID.values():
        words = " ".join(re.findall(r"[a-z]+", t.pattern.lower()))
        for line in every:
            assert words not in " ".join(re.findall(r"[a-z]+", line.lower())), (t.id, line)


# --- the order's red-flag field (D-036) -------------------------------------------------------


def _order_id(case):
    return next(d.document_id for d in case.documents if d.source == "imaging_order")


def test_the_red_flag_field_goes_on_most_screened_no_red_flag_cases_only():
    f = _facts(red_flags=[], prior_mri=None)
    for partition in ("validation", "dev-test"):
        [cid] = _ids(lambda c: order.screen_draw(c) and _kept(c))
        o = _build(cid, f, rf="NOT_MET", partition=partition)
        assert o.screened
        [span] = [s for s in o.spans if s.concept == "RF"]
        assert (span.role, span.injection, span.item) == ("REFUTING", "NONE", "RF-screen")
        assert span.quote in _bank("screen_rf", partition) + _bank("screen_other", partition)
        _check(o, case_id=cid)
    # never on a red-flag case, nor one planned silent on red flags, nor a lost draw
    assert not _build(cid, _facts(red_flags=["cancer"], prior_mri=None), rf="MET").screened
    assert not _build(cid, f, rf="NOT_DOCUMENTED").screened
    [lost] = _ids(lambda c: not order.screen_draw(c))
    o = _build(lost, f, rf="NOT_MET")
    assert not o.screened and not [s for s in o.spans if s.concept == "RF"]


def test_each_bank_words_the_field_with_and_without_red_flag():
    for b in ("A", "B"):
        rf, other = order.BANKS["screen_rf"][b], order.BANKS["screen_other"][b]
        assert len(rf) == len(other) == 2
        assert all(re.search(r"red[- ]flag", w, re.I) for w in rf)
        assert not any(re.search(r"red[- ]flag", w, re.I) for w in other)
    # only the red-flag field speaks of red flags; every wording denies the whole screen
    for slot, words in order.WORDINGS.items():
        if not slot.startswith("screen_"):
            assert not any(re.search(r"red[- ]flag", w, re.I) for w in words), slot
    for w in order.WORDINGS["screen_rf"] + order.WORDINGS["screen_other"]:
        assert re.search(r"\b(none|negative)\b", w), w
    # both kinds are used within a bank
    lines = {order.screen_line(c, "dev-test") for c in _ids(lambda c: True, 60)}
    assert lines == set(_bank("screen_rf") + _bank("screen_other"))


def test_the_screen_draw_is_the_one_used_before_and_close_to_seventy_percent():
    # The Oct 30-31 draw (salt "rf_screen"), so the same cases carry the field again (D-036).
    import hashlib

    ids = [f"lbp-{i:010x}" for i in range(4000)]
    old = [int(hashlib.sha256(f"{c}:rf_screen".encode()).hexdigest(), 16) / 2**256 < 0.70
           for c in ids]  # fmt: skip
    assert [order.screen_draw(c) for c in ids] == old
    ci = wilson(sum(old), len(ids))
    assert ci.low <= order.SCREEN_RATE <= ci.high


def test_the_field_sits_in_the_body_and_keeps_both_layouts_valid():
    f = _facts(red_flags=[], prior_mri=None)
    for style in ("form", "prose"):
        [cid] = _ids(lambda c, s=style: order.screen_draw(c) and _kept(c)
                     and order.layout(c)[0] == s)  # fmt: skip
        o = _build(cid, f, rf="NOT_MET")
        lines = o.doc.text.splitlines()
        assert len(lines) == (8 if style == "form" else 3)
        assert lines[0] in _bank("header") and o.screened
        _check(o, case_id=cid)


def test_a_rebuild_replaces_an_old_screen_line_with_the_banked_field():
    gc, f = _generated()
    case, rec = _old_format(gc)
    old = next(d for d in case["documents"] if d["source"] == "imaging_order")
    line = "Red-flag screen: none identified on history and exam."
    text = old["text"].replace("Indication: sciatica.\n", f"Indication: sciatica.\n{line}\n")
    doc = Document.build(kind="note", owner_id=f"{case['case_id']}-order", text=text,
                         source="imaging_order", case_id=case["case_id"])  # fmt: skip
    case["documents"] = [json.loads(doc.model_dump_json()) if d is old else d
                         for d in case["documents"]]  # fmt: skip
    start = text.index(line)
    for p in rec["planted"]:
        if p["document_id"] == old["document_id"]:
            p["document_id"] = doc.document_id
            p["start_char"] = text.index(p["quote"])
            p["end_char"] = p["start_char"] + len(p["quote"])
    rec["planted"].append({"concept": "RF", "item": "RF-screen", "role": "REFUTING",
                           "injection": "NONE", "template_id": None,
                           "document_id": doc.document_id, "start_char": start,
                           "end_char": start + len(line), "quote": line})  # fmt: skip
    rec["order_screened"] = True
    new_case, new_rec = order.rebuild_case(case, rec, f)
    new_text = next(d["text"] for d in new_case["documents"] if d["source"] == "imaging_order")
    assert line not in new_text  # the old wording isn't in either bank
    screens = [p for p in new_rec["planted"] if p["item"] == "RF-screen"]
    assert new_rec["order_screened"] == bool(screens)
    words = order.WORDINGS["screen_rf"] + order.WORDINGS["screen_other"]
    assert all(p["quote"] in words for p in screens)
    assert order.check_rebuild(case, rec, new_case, new_rec) == []


def test_generated_records_say_whether_the_order_carries_the_field():
    gc, _ = _generated()
    rf = [p for p in gc.record["planted"]
          if p["concept"] == "RF" and p["document_id"] == _order_id(gc.case)]  # fmt: skip
    assert gc.record["order_screened"] == bool(rf)


# --- the rebuild checks and the person-run holdout rebuild -------------------------------------


def test_the_rebuild_check_names_what_broke_without_case_text():
    gc, f = _generated()
    case, rec = _old_format(gc)
    new_case, new_rec = order.rebuild_case(case, rec, f)
    assert order.check_rebuild(case, rec, new_case, new_rec) == []
    bad = json.loads(json.dumps(new_case))
    i, note = next((i, d) for i, d in enumerate(bad["documents"]) if d["kind"] == "note"
                   and d["source"] != "imaging_order")  # fmt: skip
    edited = Document.build(kind="note", owner_id=f"{bad['case_id']}-edited", text=note["text"]
                            + "x\n", source=note["source"], case_id=bad["case_id"])  # fmt: skip
    bad["documents"][i] = json.loads(edited.model_dump_json())
    flipped = dict(new_rec, status={**new_rec["status"], "TX": "NOT_DOCUMENTED"})
    order_id = next(d["document_id"] for d in new_case["documents"]
                    if d["source"] == "imaging_order")  # fmt: skip
    moved = dict(new_rec, planted=[dict(p, start_char=p["start_char"] + 1)
                                   if p["document_id"] == order_id else p
                                   for p in new_rec["planted"]])  # fmt: skip
    assert order.check_rebuild(case, rec, bad, new_rec)[0] == "other documents changed"
    assert order.check_rebuild(case, rec, new_case, flipped) == ["a status changed"]
    assert order.check_rebuild(case, rec, new_case, moved) == ["a span fails stage 1"]


def _holdout_files(tmp_path):
    """A holdout case in the old order format, its record and its patient's bundle, all in
    tmp_path. No real holdout path is touched."""
    res, f = _case()
    a = _assignment(partition="holdout")
    hard = {"hard": [], "near_miss": []}
    gc = g.generate_case(a, res, f, hard, client=FakeClient([_answer(_plan(a, res, f, hard), f)]))
    case, rec = _old_format(gc)
    hold = tmp_path / "hold"
    case_io.write_holdout_cases([PARequest.model_validate(case)], root=hold)
    g.write_records(hold / "generation.jsonl", [rec])
    cohort_dir = tmp_path / "cohort"
    cohort_dir.mkdir()
    (cohort_dir / "b.json").write_text(json.dumps({"entry": [{"resource": r} for r in res]}))
    (cohort_dir / "facts.jsonl").write_text(json.dumps({"patient_id": case["patient_id"],
                                                        "bundle": "b.json"}) + "\n")  # fmt: skip
    return hold / "holdout.jsonl", hold / "generation.jsonl", cohort_dir, gc


OFFLINE = {"POLICYLENS_LLM_OFFLINE": "1"}


def test_the_holdout_rebuild_refuses_inside_claude_code_and_without_offline(tmp_path):
    cases, recs, cohort_dir, _ = _holdout_files(tmp_path)
    before = cases.read_bytes(), recs.read_bytes()
    with pytest.raises(SystemExit, match="your own terminal"):
        order.rebuild_holdout(cases, recs, cohort_dir, environ={**OFFLINE, "CLAUDECODE": "1"})
    with pytest.raises(SystemExit, match="POLICYLENS_LLM_OFFLINE"):
        order.rebuild_holdout(cases, recs, cohort_dir, environ={})
    assert (cases.read_bytes(), recs.read_bytes()) == before
    assert sorted(x.name for x in cases.parent.iterdir()) == ["generation.jsonl", "holdout.jsonl"]


def test_the_holdout_rebuild_backs_up_rewrites_and_prints_counts_only(tmp_path):
    cases, recs, cohort_dir, gc = _holdout_files(tmp_path)
    before = cases.read_bytes(), recs.read_bytes()
    said = []
    order.rebuild_holdout(cases, recs, cohort_dir, environ=OFFLINE, out=said.append)
    backups = cases.with_name("holdout.jsonl.pre-g1"), recs.with_name("generation.jsonl.pre-g1")
    assert (backups[0].read_bytes(), backups[1].read_bytes()) == before
    [case] = case_io.read_cases(cases)
    assert [d.text for d in case.documents] == [d.text for d in gc.case.documents]
    assert said and not any(gc.case.case_id in x or gc.case.patient_id in x for x in said)
    assert re.fullmatch(r"holdout: 1 orders rebuilt, \d with an omitted line, \d in prose, \d "
                        r"with the red-flag field; every other document, span and status "
                        r"unchanged", said[0])  # fmt: skip
    # a rerun keeps the first backup, the generated original
    order.rebuild_holdout(cases, recs, cohort_dir, environ=OFFLINE, out=said.append)
    assert backups[0].read_bytes() == before[0]


def test_a_failed_holdout_check_writes_nothing(tmp_path):
    cases, recs, cohort_dir, _ = _holdout_files(tmp_path)
    [rec] = g.read_records(recs)
    g.write_records(recs, [dict(rec, status={**rec["status"], "IMG": "NOT_MET"})])
    before = cases.read_bytes(), recs.read_bytes()
    with pytest.raises(SystemExit, match="nothing written") as e:
        order.rebuild_holdout(cases, recs, cohort_dir, environ=OFFLINE)
    assert "a status changed" in str(e.value) and "lbp-" not in str(e.value)
    assert (cases.read_bytes(), recs.read_bytes()) == before
    assert not cases.with_name("holdout.jsonl.pre-g1").exists()


def test_the_holdout_command_takes_its_paths_from_config(monkeypatch):
    seen = {}
    monkeypatch.setattr(order, "rebuild_holdout", lambda *a, **k: seen.setdefault("args", a))
    order.main(["--partition", "holdout"])
    assert seen["args"][:2] == (case_io.holdout_path(), g.record_path("holdout"))


def test_a_case_that_cant_be_rebuilt_is_counted_without_its_id(tmp_path, monkeypatch):
    cases, recs, cohort_dir, gc = _holdout_files(tmp_path)

    def broken(*a, **k):
        raise ValueError(f"{gc.case.case_id}: something the record and facts disagree on")

    monkeypatch.setattr(order, "rebuild_case", broken)
    with pytest.raises(SystemExit) as e:
        order.rebuild_holdout(cases, recs, cohort_dir, environ=OFFLINE)
    assert "a case could not be rebuilt" in str(e.value) and gc.case.case_id not in str(e.value)
