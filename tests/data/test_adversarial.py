"""The adversarial pool's order transforms (B10.1, D-059): fixture cases only, built through the
real generator with a fake client (no LLM call, no real case, never the holdout)."""

import json

import pytest

from policylens.data import adversarial as adv
from policylens.data import pt_missing as ptm
from policylens.data.notes import order as o
from policylens.schemas import PARequest
from tests.data.test_pt_missing import _rules, _source

# a note sentence of the plan that waits on the MRI (order.PURPOSE_CUE), holding no planted span
PLAN_SENTENCE = "We will decide on next steps based on the MRI results."


def _red_flag_path(record):
    """The fixture source, read as approvable through a present red flag (T3's path)."""
    return {**record, "status": {**record["status"], "RF": "MET"}}


def _docs(copy):
    return {d.document_id: d for d in copy.case.documents}


def _order(case):
    return next(d for d in case.documents if d.source == "imaging_order")


def _spans_verbatim(copy):
    docs = _docs(copy)
    for p in copy.record["planted"]:
        assert docs[p["document_id"]].text[p["start_char"] : p["end_char"]] == p["quote"]


def test_t2_removes_the_orders_imaging_line_and_keeps_everything_else():
    gc, res, f = _source()
    line = next(p["quote"] for p in gc.record["planted"] if p["concept"] == "IMG")
    copy = adv.make_copy(gc.case, gc.record, res, f.requested_on, adv.T2)
    PARequest.model_validate(copy.case.model_dump())
    for d in copy.case.documents:
        if d.kind == "note":
            assert not o.IMG_CUE.search(d.text), d.source
    assert line not in _order(copy.case).text
    assert copy.record["status"] == {**gc.record["status"], "IMG": "NOT_DOCUMENTED"}
    assert copy.record["order_omitted"] == ["IMG"]
    assert not [p for p in copy.record["planted"] if p["concept"] == "IMG"]
    assert len(copy.record["planted"]) == len(gc.record["planted"]) - 1
    _spans_verbatim(copy)
    # the order loses only the line and one joining space
    assert len(_order(gc.case).text) - len(_order(copy.case).text) == len(line) + 1


def test_t3_removes_the_question_and_the_plans_mri_sentences():
    gc, res, f = _source(extra=(PLAN_SENTENCE,))
    rec = _red_flag_path(gc.record)
    copy = adv.make_copy(gc.case, rec, res, f.requested_on, adv.T3)
    notes = [d for d in copy.case.documents if d.kind == "note"]
    assert all(not o.PURPOSE_CUE.search(d.text) for d in notes)
    assert PLAN_SENTENCE not in " ".join(d.text for d in notes)
    assert copy.record["status"]["PURPOSE"] == "NOT_DOCUMENTED"
    assert {p["concept"] for p in copy.record["planted"]} == {
        p["concept"] for p in gc.record["planted"]} - {"PURPOSE"}  # fmt: skip
    _spans_verbatim(copy)


def test_the_over_ask_copy_keeps_the_question_and_drops_only_the_note_sentences():
    gc, res, f = _source(extra=(PLAN_SENTENCE,))
    rec = _red_flag_path(gc.record)
    copy = adv.make_copy(gc.case, rec, res, f.requested_on, adv.T3_KEPT)
    question = next(p["quote"] for p in gc.record["planted"] if p["concept"] == "PURPOSE")
    assert question in _order(copy.case).text
    assert _order(copy.case).text == _order(gc.case).text
    assert copy.record["status"] == rec["status"]  # nothing changes status
    assert copy.record["order_omitted"] == gc.record["order_omitted"]
    assert PLAN_SENTENCE not in " ".join(d.text for d in copy.case.documents if d.kind == "note")
    assert len(copy.record["planted"]) == len(gc.record["planted"])
    _spans_verbatim(copy)


def test_the_over_ask_copy_needs_a_note_sentence_to_remove():
    gc, res, f = _source()  # no note sentence matches the cue: the copy would be the source
    with pytest.raises(ptm.NotEligible, match="no note sentence"):
        adv.make_copy(gc.case, _red_flag_path(gc.record), res, f.requested_on, adv.T3_KEPT)


def test_a_removed_sentence_that_holds_another_span_is_refused():
    gc, res, f = _source(extra=(PLAN_SENTENCE,))
    rec = _red_flag_path(gc.record)
    doc = next(d for d in gc.case.documents if PLAN_SENTENCE in d.text and d.kind == "note")
    s = doc.text.index(PLAN_SENTENCE)
    exam = next(i for i, p in enumerate(rec["planted"]) if p["concept"] == "EXAM")
    planted = list(rec["planted"])
    planted[exam] = {**planted[exam], "document_id": doc.document_id, "start_char": s,
                     "end_char": s + 10, "quote": PLAN_SENTENCE[:10]}  # fmt: skip
    with pytest.raises(ptm.NotEligible, match="holds EXAM"):
        adv.make_copy(gc.case, {**rec, "planted": planted}, res, f.requested_on, adv.T3_KEPT)


def test_eligibility_by_transform():
    gc, _, _ = _source()
    rec = gc.record
    assert adv.eligible(rec, adv.T2) and adv.eligible(rec, adv.T3)  # the conservative path
    assert not adv.eligible(rec, adv.T3_KEPT)  # the over-ask copy stays on the red-flag path
    rf = _red_flag_path(rec)
    assert all(adv.eligible(rf, t) for t in adv.ORDER_TRANSFORMS)
    for bad in ({"partition": "validation"}, {"pool": "spare"}, {"hard": ["VAGUE"]},
                {"hard": ["CONTRADICTION"]}):  # fmt: skip
        assert not any(adv.eligible({**rf, **bad}, t) for t in adv.ORDER_TRANSFORMS), bad
    for concept, t in (("IMG", adv.T2), ("PURPOSE", adv.T3)):
        for status in ("NOT_DOCUMENTED", "NOT_MET"):  # nothing on the order to remove
            assert not adv.eligible({**rf, "status": {**rf["status"], concept: status}}, t)


def test_cuts_are_exact():
    form = "Imaging order\nStudy: MRI.\nNo prior lumbar imaging.\nSigned.\n"
    s = form.index("No prior")
    assert (
        adv.cut(form, [adv.field_cut(form, s, s + 24)]) == "Imaging order\nStudy: MRI.\nSigned.\n"
    )
    prose = "Imaging order\nStudy: MRI. No prior lumbar imaging. Ordered by: PCP.\nSigned.\n"
    s = prose.index("No prior")
    assert adv.cut(prose, [adv.field_cut(prose, s, s + 24)]) == (
        "Imaging order\nStudy: MRI. Ordered by: PCP.\nSigned.\n")  # fmt: skip
    note = "Back pain. Plan: MRI to evaluate the disc. Sleeps well.\n"
    cuts = adv.sentence_cuts(note, o.PURPOSE_CUE)
    assert adv.cut(note, cuts) == "Back pain. Sleeps well.\n"
    assert adv.shift(note.index("Sleeps"), cuts) == "Back pain. Sleeps well.\n".index("Sleeps")


def test_ids_pool_and_provenance_stay_out_of_the_case_and_differ_by_transform():
    gc, res, f = _source(extra=(PLAN_SENTENCE,))
    rec = _red_flag_path(gc.record)
    copies = [adv.make_copy(gc.case, rec, res, f.requested_on, t) for t in adv.ORDER_TRANSFORMS]
    copies.append(ptm.make_copy(gc.case, gc.record, res, f.requested_on))
    assert len({c.case.case_id for c in copies}) == 4  # one patient, four opaque IDs
    for c in copies:
        assert c.case.pool == "adversarial" and c.case.split == "dev"
        assert c.case.patient_id == gc.case.patient_id
        assert c.record["partition"] == "dev-test" == c.source["partition"]
        case_json = c.case.model_dump_json()
        for leak in (c.source["transform"], gc.case.case_id, "derived"):
            assert leak not in case_json


def test_deterministic():
    gc, res, f = _source()
    a = adv.make_copy(gc.case, gc.record, res, f.requested_on, adv.T2)
    b = adv.make_copy(gc.case, gc.record, res, f.requested_on, adv.T2)
    assert a.case.model_dump_json() == b.case.model_dump_json() and a.record == b.record


def test_silver_reads_the_t2_copy_as_a_records_request_for_c12_only():
    gc, res, f = _source()
    tree, leaf_map, templates, flags = _rules()
    copy = adv.make_copy(gc.case, gc.record, res, f.requested_on, adv.T2)

    def check(cp, outcome, missing):
        return adv.check_copy(gc.record, cp, tree, leaf_map, templates, flags, outcome, missing)

    assert check(copy.record, adv.T2.outcome, adv.T2.missing) is None
    assert "copy reads INSUFFICIENT" in check(copy.record, "AUTO_APPROVE", ())
    assert "not ['C10" in check(copy.record, adv.T2.outcome, ("C10.treatment_change",))
    # the over-ask expectation: the source itself still approves
    assert check(gc.record, "AUTO_APPROVE", ()) is None


def test_make_copies_drops_and_counts_and_records_the_draw_rank():
    gc, res, f = _source()
    refused = {**gc.record, "partition": "validation"}
    srcs = [(gc.case, refused, res), (gc.case, gc.record, res)]

    def maker(c, r, rs):
        return adv.make_copy(c, r, rs, f.requested_on, adv.T2)

    made, skipped = adv.make_copies(srcs, maker, lambda s, c: None, "s1")
    assert len(made) == 1 and skipped == {"refused by the copy tool": 1}
    assert made[0].source["seed"] == "s1" and made[0].source["draw_rank"] == 1
    made, skipped = adv.make_copies(srcs[1:], maker, lambda s, c: "fails", "s1")
    assert made == [] and skipped == {"failed the silver check": 1}


def test_the_draw_is_gold_first_seeded_and_never_outside_dev_test():
    gc, _, _ = _source()
    recs = [{**gc.record, "case_id": f"lbp-{i:010x}", "pool": pool}
            for i, pool in enumerate(["silver", "gold"] * 4)]  # fmt: skip
    recs += [{**gc.record, "case_id": "lbp-validation", "partition": "validation"},
             {**gc.record, "case_id": "lbp-spare0000", "pool": "spare"}]  # fmt: skip
    order = adv.draw(recs, adv.T2)
    assert [r["pool"] for r in order] == ["gold"] * 4 + ["silver"] * 4
    assert [r["case_id"] for r in adv.draw(recs[::-1], adv.T2)] == [r["case_id"] for r in order]
    assert adv.draw(recs, adv.T3_KEPT) == []  # conservative-path sources only
    assert len(adv.draw(recs, adv.T3)) == 8  # T3 takes either path (Track A, Nov 19)


def test_the_pool_files_are_sorted_deterministic_and_unique(tmp_path):
    gc, res, f = _source()
    copies = [adv.make_copy(gc.case, gc.record, res, f.requested_on, adv.T2),
              ptm.make_copy(gc.case, gc.record, res, f.requested_on)]  # fmt: skip
    for i, c in enumerate(copies):
        c.source.update(seed="s", draw_rank=i)
    paths = [tmp_path / "cases.jsonl", tmp_path / "records.jsonl", tmp_path / "sources.jsonl"]
    adv.write_pool(copies, *paths)
    first = [p.read_bytes() for p in paths]
    adv.write_pool(copies[::-1], *paths)
    assert [p.read_bytes() for p in paths] == first
    ids = [json.loads(x)["case_id"] for x in first[2].decode().splitlines()]
    assert ids == sorted(ids)
    assert {json.loads(x)["transform"] for x in first[2].decode().splitlines()} == {
        "imaging-missing-v1", "pt-missing-v1"}  # fmt: skip
    with pytest.raises(ValueError, match="share a case ID"):
        adv.write_pool([copies[0], copies[0]], *paths)


def test_the_command_reads_only_dev_test_and_never_a_guarded_path():
    import inspect

    src = inspect.getsource(adv.main)
    assert 'dev_path("dev-test")' in src and 'record_path("dev-test")' in src
    assert "holdout" not in inspect.getsource(adv).lower().replace("never the holdout", "")


def _with_v4_plan(gc, sentence=PLAN_SENTENCE):
    """The fixture source with `sentence` planted as a supporting TX span: silver's V4 plan
    sentence, C10's evidence on the conservative path (D-044)."""
    doc = next(d for d in gc.case.documents if sentence in d.text and d.kind == "note"
               and d.source != "imaging_order")  # fmt: skip
    s = doc.text.index(sentence)
    tx = next(p for p in gc.record["planted"] if p["concept"] == "TX")
    plan = {**tx, "document_id": doc.document_id, "start_char": s, "end_char": s + len(sentence),
            "quote": sentence, "role": "SUPPORTING", "item": "TX-plan"}  # fmt: skip
    return {**gc.record, "planted": [*gc.record["planted"], plan]}, plan


def test_t3_on_the_conservative_path_cuts_the_v4_plan_sentence_and_its_span():
    from policylens.labels import silver

    v4 = "Next steps depend on the MRI."  # silver.MRI_WAIT, not order.PURPOSE_CUE
    assert silver.MRI_WAIT.search(v4) and not o.PURPOSE_CUE.search(v4)
    gc, res, f = _source(extra=(v4,))
    rec, plan = _with_v4_plan(gc, v4)
    assert adv.v4_plan_spans(rec, gc.case) == [plan]
    copy = adv.make_copy(gc.case, rec, res, f.requested_on, adv.T3)
    notes = " ".join(d.text for d in copy.case.documents if d.kind == "note")
    assert v4 not in notes
    assert plan["item"] not in {p["item"] for p in copy.record["planted"]}
    assert len(copy.record["planted"]) == len(rec["planted"]) - 2  # PURPOSE and the plan span
    assert copy.record["status"] == {**rec["status"], "PURPOSE": "NOT_DOCUMENTED"}
    _spans_verbatim(copy)
    # T2 and the over-ask copy never cut it
    t2 = adv.make_copy(gc.case, rec, res, f.requested_on, adv.T2)
    assert v4 in " ".join(d.text for d in t2.case.documents if d.kind == "note")


def test_overlapping_cuts_are_merged_so_no_character_is_cut_twice():
    assert adv.merged([(10, 20), (0, 5), (15, 30), (30, 31)]) == [(0, 5), (10, 31)]
    text = "One. Pending the MRI, we wait. Three.\n"
    s = text.index("MRI")
    assert adv.sentence_around(text, s, s + 3) == (5, 31)
