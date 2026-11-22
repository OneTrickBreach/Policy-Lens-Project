"""Pre-filled sheets for the adversarial copies (B10.1, labels/prefill.py): fixture cases only,
built through the real generator with a fake client (no LLM call, no real case, never the
holdout). The fixture source's silver labels, relabeled by a person's handle, stand in for its
settled gold."""

import csv
import io
import re
from datetime import date

import pytest

from policylens.data import adversarial as adv
from policylens.data import pt_missing as ptm
from policylens.labels import prefill, sheets, silver
from tests.data.test_adversarial import PLAN_SENTENCE, _red_flag_path
from tests.data.test_pt_missing import CARE_SENTENCE, _rules, _source

BLIND = ("planted", "manifest", "template", "injection", "intended", "near_miss", "distractor")


def _gold(gc):
    """The source's labels per leaf, as a person's settled gold would be."""
    tree, leaf_map, templates, _ = _rules()
    as_silver = gc.case.model_copy(update={"pool": "silver"})
    _, labels = silver.build([gc.record], [as_silver], tree, leaf_map, None, templates)
    return {x.criterion_id: x.model_copy(update={"annotator": "teja"}) for x in labels}


def _rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def _by_leaf(rows):
    out = {}
    for r in rows:
        out.setdefault(r["criterion_id"], []).append(r)
    return out


def _verbatim(copy, rows):
    docs = {d.document_id: d for d in copy.case.documents}
    n = 0
    for r in rows:
        if r["quote"]:
            s = int(r["start_char"])
            assert docs[r["document_id"]].text[s : s + len(r["quote"])] == r["quote"]
            n += 1
    return n


def _t2(gc, res, f):
    copy = adv.make_copy(gc.case, gc.record, res, f.requested_on, adv.T2)
    copy.source.update(seed="s", draw_rank=0)
    return copy


def test_t2_prefill_moves_every_span_and_sets_the_removed_leaf_not_documented():
    gc, res, f = _source()
    tree, *_ = _rules()
    gold = _gold(gc)
    copy = _t2(gc, res, f)
    text, redecide = prefill.sheet(copy, gc.case, gold, tree)
    rows = _rows(text)
    by = _by_leaf(rows)
    assert list(by) == [lf.id for lf in tree.leaves()]  # every leaf, in tree order
    (c12,) = by["C12.first_lumbar_mri"]
    assert (c12["status"], c12["quote"], c12["document_id"]) == ("NOT_DOCUMENTED", "", "")
    assert redecide == []
    for leaf, label in gold.items():
        if leaf == "C12.first_lumbar_mri":
            continue
        assert {r["status"] for r in by[leaf]} == {label.status}
        assert sum(bool(r["quote"]) for r in by[leaf]) == len(label.evidence)
    moved = _verbatim(copy, rows)
    assert moved == sum(len(x.evidence) for k, x in gold.items() if k != "C12.first_lumbar_mri")
    assert all(r["case_id"] == copy.case.case_id for r in rows)


def test_a_prefilled_sheet_passes_import_as_is():
    gc, res, f = _source()
    tree, _, _, flags = _rules()
    copy = _t2(gc, res, f)
    text, _ = prefill.sheet(copy, gc.case, _gold(gc), tree)
    labels = sheets.import_sheet(text, [copy.case], tree, "deva", date(2026, 11, 19), flags)
    assert len(labels) == len(list(tree.leaves()))
    assert all(x.annotator == "deva" for x in labels)  # the confirmer, not the source's labeler
    assert all(f"derived from {gc.case.case_id} by {adv.T2.name}" in x.notes for x in labels)


def test_a_leaf_whose_gold_span_was_cut_is_left_for_the_person_to_decide():
    gc, res, f = _source()
    tree, _, _, flags = _rules()
    gold = _gold(gc)
    order = next(d for d in gc.case.documents if d.source == "imaging_order")
    line = next(p for p in gc.record["planted"] if p["concept"] == "IMG")
    # another leaf's gold cites the order's imaging line, which T2 removes
    c9 = gold["C9.findings_documented"]
    span = order.span(line["start_char"], line["end_char"])
    extra = c9.evidence[0].model_copy(update={"span": span})
    gold["C9.findings_documented"] = c9.model_copy(update={"evidence": [*c9.evidence, extra]})
    copy = _t2(gc, res, f)
    text, redecide = prefill.sheet(copy, gc.case, gold, tree)
    assert redecide == [("C9.findings_documented", 1, len(c9.evidence) + 1)]
    c9_rows = _by_leaf(_rows(text))["C9.findings_documented"]
    assert {r["status"] for r in c9_rows} == {""}  # no status until the person decides
    assert sum(bool(r["quote"]) for r in c9_rows) == len(c9.evidence)  # the rest are kept
    with pytest.raises(sheets.SheetError):
        sheets.import_sheet(text, [copy.case], tree, "deva", date(2026, 11, 19), flags)
    note = prefill.guide(copy.case.case_id, redecide)
    assert "C9.findings_documented: 1 of" in note


def test_the_over_ask_copy_keeps_every_status():
    gc, res, f = _source(extra=(PLAN_SENTENCE,))
    tree, *_ = _rules()
    rec = _red_flag_path(gc.record)
    copy = adv.make_copy(gc.case, rec, res, f.requested_on, adv.T3_KEPT)
    copy.source.update(seed="s", draw_rank=0)
    gold = _gold(gc)
    text, redecide = prefill.sheet(copy, gc.case, gold, tree)
    by = _by_leaf(_rows(text))
    assert redecide == []
    assert {k: {r["status"] for r in v} for k, v in by.items()} == {
        k: {x.status} for k, x in gold.items()}  # fmt: skip


def test_t1_drops_spans_of_removed_care_and_sets_c2_not_documented():
    gc, res, f = _source()
    tree, *_ = _rules()
    gold = _gold(gc)
    copy = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    copy.source.update(seed="s", draw_rank=0)
    text, _ = prefill.sheet(copy, gc.case, gold, tree)
    rows = _rows(text)
    (c2,) = _by_leaf(rows)["C2.conservative_mgmt"]
    assert (c2["status"], c2["quote"]) == ("NOT_DOCUMENTED", "")
    _verbatim(copy, rows)
    assert CARE_SENTENCE not in "".join(r["quote"] for r in rows)


def test_the_prefilled_files_are_blind(tmp_path):
    gc, res, f = _source()
    tree, *_ = _rules()
    copy = _t2(gc, res, f)
    prefill.export(copy, gc.case, _gold(gc), tree, tmp_path)
    names = sorted(p.name for p in tmp_path.iterdir())
    cid = copy.case.case_id
    assert names == [f"{cid}.csv", f"{cid}.md", f"{cid}.prefill.md"]
    # what the pre-fill adds: the columns it fills, and the note beside it (the chart and the
    # quotes are the case's own text, claim and clause the tree's, as in a blank export)
    rows = _rows((tmp_path / f"{cid}.csv").read_text(encoding="utf-8"))
    added = [v for r in rows for k, v in r.items() if k not in ("quote", "claim", "policy_clause")]
    blob = "\n".join([*added, (tmp_path / f"{cid}.prefill.md").read_text()]).lower()
    for field in (*BLIND, "seed", "draw_rank"):  # as field names, not inside a word
        assert not re.search(rf"\b{field}", blob), field


def test_rebuild_refuses_a_copy_that_isnt_the_committed_one():
    gc, res, f = _source()
    copy = _t2(gc, res, f)
    assert prefill.rebuild(copy.case, copy.source, gc.case, gc.record, res).case == copy.case
    other = copy.case.model_copy(update={"requested_on": date(2020, 1, 1)})
    with pytest.raises(prefill.PrefillError, match="isn't the committed copy"):
        prefill.rebuild(other, copy.source, gc.case, gc.record, res)


def test_t1_removes_the_conservative_care_leaf():
    _, leaf_map, _, _ = _rules()
    assert prefill.REMOVED[ptm.TRANSFORM] == tuple(
        sorted(k for k, r in leaf_map.items() if r.concept == "CONS")
    )


def test_care_cuts_reproduce_the_dropped_text():
    for text in (
        "Back pain for weeks. Did PT twice. Sleeps well.\nNaproxen helps a bit. Walks.\n",
        "No care here. Still none.",
        "Did PT. Did PT again.  Then rest.",
    ):
        assert adv.cut(text, ptm.care_cuts(text)) == ptm.drop_care_sentences(text)
