"""Labeling sheets (B6.5) on the pipeline fixture's tree and cases: a blind export, a round
trip, and every refusal the spec lists, each reported with its row number."""

import csv
import io
from datetime import date

import pytest

from policylens.labels import sheets
from policylens.schemas import PARequest
from tests.fixtures import pipeline as fx

ON = date(2026, 11, 1)


def _filled(labels=None, *, with_start=False) -> str:
    """A sheet filled from the fixture's gold labels (a stand-in for a person's work)."""
    labels = labels if labels is not None else fx.gold()
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(sheets.COLUMNS)
    text = {leaf.id: (leaf.claim, leaf.text) for leaf in fx.TREE.leaves()}
    for lab in labels:
        if not lab.evidence:
            w.writerow([lab.case_id, lab.criterion_id, *text[lab.criterion_id], lab.status,
                        "", "", "", "", "", lab.notes])  # fmt: skip
        for e in lab.evidence:
            w.writerow([lab.case_id, lab.criterion_id, *text[lab.criterion_id], lab.status,
                        e.span.document_id, e.span.quote,
                        e.span.start_char if with_start else "", e.stance, e.support,
                        lab.notes or ("conflicting records" if lab.status == "NEEDS_JUDGMENT"
                                      else "")])  # fmt: skip
    return buf.getvalue()


def _import(text, cases=None, annotator="dp"):
    return sheets.import_sheet(text, cases or fx.cases(), fx.TREE, annotator, ON)


def _problems(text, **kw):
    with pytest.raises(sheets.SheetError) as e:
        _import(text, **kw)
    return e.value.problems


def test_round_trip_gives_the_same_labels():
    got = {(x.case_id, x.criterion_id): x for x in _import(_filled())}
    for want in fx.gold():
        g = got[(want.case_id, want.criterion_id)]
        assert g.status == want.status and g.annotator == "dp" and g.labeled_on == ON
        assert [(e.span, e.stance, e.support) for e in g.evidence] == [
            (e.span, e.stance, e.support) for e in want.evidence]  # fmt: skip


def test_export_is_blind_and_complete(tmp_path):
    paths = sheets.export(fx.cases(), fx.TREE, tmp_path)
    assert len(paths) == 2 * len(fx.cases())
    blob = "\n".join(p.read_text(encoding="utf-8") for p in paths).lower()
    for field in ("planted", "manifest", "template", "injection", "intended", "near_miss",
                  "distractor"):  # fmt: skip
        assert field not in blob
    case = fx.cases()[0]
    chart = (tmp_path / f"{case.case_id}.md").read_text(encoding="utf-8")
    for d in case.documents:
        assert d.document_id in chart and d.text.rstrip("\n") in chart
    rows = list(csv.DictReader(io.StringIO((tmp_path / f"{case.case_id}.csv").read_text("utf-8"))))
    assert [r["criterion_id"] for r in rows] == [leaf.id for leaf in fx.TREE.leaves()]
    assert all(r["status"] == "" for r in rows)
    # The status answers the claim; the policy clause sits beside it for reference.
    assert [(r["claim"], r["policy_clause"]) for r in rows] == [
        (leaf.claim, leaf.text) for leaf in fx.TREE.leaves()
    ]


def _edit(text, row, **changes):
    rows = list(csv.DictReader(io.StringIO(text)))
    rows[row - 2].update(changes)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=sheets.COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def _row_of(text, case_id, criterion, status=None):
    for i, r in enumerate(csv.DictReader(io.StringIO(text)), start=2):
        if r["case_id"] == case_id and r["criterion_id"] == criterion and (
                status is None or r["status"] == status):  # fmt: skip
            return i
    raise LookupError


@pytest.mark.parametrize(("change", "message"), [
    ({"quote": "No green flag symptoms."}, "not at start_char"),  # offsets must match
    ({"stance": "MAYBE"}, "stance"),
    ({"support": "CONTRADICTED"}, "CONTRADICTED"),
    ({"status": "UNSURE"}, "status"),
    ({"document_id": "note:nope:000000000000"}, "no document"),
])  # fmt: skip
def test_row_problems_are_refused_with_row_numbers(change, message):
    text = _filled(with_start=True)
    row = _row_of(text, "fx-01-clean", fx.RED)
    problems = _problems(_edit(text, row, **change))
    assert any(f"row {row}" in p and message in p for p in problems), problems


def test_inexact_and_ambiguous_quotes():
    text = _filled()
    row = _row_of(text, "fx-01-clean", fx.RED)
    assert any("not found verbatim" in p for p in
               _problems(_edit(text, row, quote="No red-flag symptoms.")))  # fmt: skip
    # The copy-forward case repeats a sentence: without start_char it is ambiguous.
    cf = next(c for c in fx.cases() if c.case_id == "fx-06-copy-forward")
    rep = "Interval history unchanged."
    row = _row_of(text, "fx-06-copy-forward", fx.RED)
    edited = _edit(text, row, document_id=cf.documents[0].document_id, quote=rep,
                   stance="REFUTES", support="NOT_ENTAILED")  # fmt: skip
    assert any("occurs" in p and "start_char" in p for p in _problems(edited))


def test_status_evidence_rules():
    text = _filled()
    row = _row_of(text, "fx-01-clean", fx.CONSERVATIVE)
    # The row holds a SUPPORTS/ENTAILED span: relabeled NOT_DOCUMENTED or NOT_MET, it's refused.
    assert any("NOT_DOCUMENTED can't" in p for p in
               _problems(_edit(text, row, status="NOT_DOCUMENTED")))  # fmt: skip
    assert any("NOT_MET needs" in p for p in _problems(_edit(text, row, status="NOT_MET")))
    row = _row_of(text, "fx-02-near-miss", fx.CONSERVATIVE)
    assert any("MET needs" in p for p in _problems(_edit(text, row, status="MET")))


def test_a_contradiction_needs_no_rubric_gap_note():
    text = _filled()
    rows = [
        i
        for i, r in enumerate(csv.DictReader(io.StringIO(text)), start=2)
        if r["case_id"] == "fx-07-contradiction" and r["criterion_id"] == fx.CONSERVATIVE
    ]
    for row in rows:
        text = _edit(text, row, notes="")
    # a contradiction is a judgment the rubric prescribes, so it needs no "rubric is missing"
    # note (rubric v1, rule 5); a non-contradiction still does (see the test below)
    got = {(x.case_id, x.criterion_id): x for x in _import(text)}
    assert got[("fx-07-contradiction", fx.CONSERVATIVE)].status == "NEEDS_JUDGMENT"


def test_missing_leaf_unknown_criterion_and_mixed_status():
    text = _filled([x for x in fx.gold() if not (x.case_id == "fx-05-silent"
                                                 and x.criterion_id == fx.RADICULAR)])  # fmt: skip
    assert any("fx-05-silent: no label for" in p for p in _problems(text))
    full = _filled()
    row = _row_of(full, "fx-01-clean", fx.RED)
    assert any("not a leaf" in p for p in _problems(_edit(full, row, criterion_id="C9.nope")))
    rows = [
        i
        for i, r in enumerate(csv.DictReader(io.StringIO(full)), start=2)
        if r["case_id"] == "fx-07-contradiction" and r["criterion_id"] == fx.CONSERVATIVE
    ]
    assert len(rows) == 2
    assert any("mixed statuses" in p for p in _problems(_edit(full, rows[1], status="MET")))


def test_holdout_cases_and_names_are_refused(tmp_path):
    holdout = [PARequest.model_validate({**c.model_dump(), "split": "holdout"})
               for c in fx.cases()]  # fmt: skip
    assert any("holdout" in p for p in _problems(_filled(), cases=holdout))
    with pytest.raises(sheets.SheetError, match="handle"):
        _import(_filled(), annotator="Jane Q Labeler")
    with pytest.raises(sheets.SheetError, match="holdout"):
        sheets.export(holdout, fx.TREE, tmp_path / "never")
    assert not (tmp_path / "never").exists()


def test_merge_keeps_each_annotator(tmp_path):
    out = tmp_path / "gold.jsonl"
    sheets.merge(out, _import(_filled(), annotator="dp"))
    sheets.merge(out, _import(_filled(), annotator="ib"))
    sheets.merge(out, _import(_filled(), annotator="dp"))  # a re-import replaces, not appends
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 * len(fx.gold())
    assert lines == sorted(lines, key=lambda x: x.split('"case_id":"')[1][:20])  # stable order


def test_a_red_flag_leaf_may_keep_a_screen_beside_the_present_item():
    # rubric v1, "A present item and a screen": MET, and the screen stays REFUTES/ENTAILED
    case = fx.cases()[0]
    doc = case.documents[0]
    words = doc.text.split(".")[0] + "."
    sup = sheets.LabeledSpan(span=doc.span(0, len(words)), stance="SUPPORTS", support="ENTAILED")
    ref = sheets.LabeledSpan(span=doc.span(0, len(words)), stance="REFUTES", support="ENTAILED")
    assert sheets._status_rules("MET", [sup, ref], red_flag=True) is None
    assert "except on a red-flag leaf" in sheets._status_rules("MET", [sup, ref])
    assert sheets._status_rules("MET", [ref], red_flag=True) is not None  # still needs support
    assert sheets.red_flags_for(fx.TREE.model_copy(update={"tree_version": "v1"})) == [
        "C4.rf_trauma", "C5.rf_cancer_infection", "C6.rf_neurologic"]  # fmt: skip


def test_a_sheet_saved_by_excel_with_a_byte_order_mark_imports(tmp_path):
    # Excel's "CSV UTF-8" starts the file with a BOM; reading with utf-8-sig drops it, and
    # import_sheet drops one left in the text
    want = _import(_filled())
    path = tmp_path / "sheet.csv"
    path.write_bytes(b"\xef\xbb\xbf" + _filled().encode("utf-8"))
    assert _import(path.read_text(encoding=sheets.SHEET_ENCODING)) == want
    assert _import(path.read_text(encoding="utf-8")) == want


def test_red_flags_for_raises_on_a_missing_or_mismatched_file(tmp_path):
    tree = fx.TREE.model_copy(update={"tree_version": "v9"})
    with pytest.raises(ValueError, match="no red_flags.v9.json"):
        sheets.red_flags_for(tree, tmp_path)
    (tmp_path / "red_flags.v9.json").write_text('{"tree_version": "v8", "red_flags": []}')
    with pytest.raises(ValueError, match="for tree v8, not v9"):
        sheets.red_flags_for(tree, tmp_path)
    (tmp_path / "red_flags.v9.json").write_text('{"tree_version": "v9", "red_flags": ["X"]}')
    assert sheets.red_flags_for(tree, tmp_path) == ["X"]


def test_only_v0_or_a_frozen_tree_is_used(tmp_path):
    # D-032, as Track C's runner checks: past v0, the version's frozen.json entry, its hash and
    # its red flags must all match. The real frozen v1 passes.
    import json

    from policylens.config import CRITERIA_DIR
    from policylens.schemas import CriteriaTree

    v1 = CriteriaTree.model_validate_json((CRITERIA_DIR / "criteria_tree.v1.json").read_text(
        encoding="utf-8"))  # fmt: skip
    assert sheets.require_frozen(v1) == sheets.red_flags_for(v1)
    v0 = fx.TREE  # v0 predates the freeze
    assert sheets.require_frozen(v0) == sheets.red_flags_for(v0)
    for name in ("red_flags.v1.json", "frozen.json"):
        (tmp_path / name).write_text((CRITERIA_DIR / name).read_text(encoding="utf-8"))
    (tmp_path / "red_flags.v9.json").write_text('{"tree_version": "v9", "red_flags": []}')
    with pytest.raises(ValueError, match="isn't frozen"):
        sheets.require_frozen(v1.model_copy(update={"tree_version": "v9"}), tmp_path)
    leaf = v1.leaves()[0]
    edited = json.loads(v1.model_dump_json())
    edited["root"]["children"][0]["children"][0]["children"][0]["claim"] = leaf.claim + " (edited)"
    with pytest.raises(ValueError, match="hash differs"):
        sheets.require_frozen(CriteriaTree.model_validate(edited), tmp_path)


def test_a_judgment_the_rubric_prescribes_needs_no_note(monkeypatch):
    # contradictions anywhere, and C4/C6 (rubric v1), aren't rubric gaps; other leaves still
    # need the note
    case = fx.cases()[0]
    doc = case.documents[0]
    end = len(doc.text.split(".")[0]) + 1
    sup = sheets.LabeledSpan(span=doc.span(0, end), stance="SUPPORTS", support="ENTAILED")
    ref = sheets.LabeledSpan(span=doc.span(0, end), stance="REFUTES", support="ENTAILED")
    weak = sheets.LabeledSpan(span=doc.span(0, end), stance="SUPPORTS", support="NOT_ENTAILED")
    assert sheets.rubric_prescribes_judgment(fx.CONSERVATIVE, [sup, ref])
    assert not sheets.rubric_prescribes_judgment(fx.CONSERVATIVE, [weak])
    assert sheets.rubric_prescribes_judgment("C4.rf_trauma", [weak])
    assert sheets.rubric_prescribes_judgment("C6.rf_neurologic", [])

    def nj_rows(crit, ev):
        labs = [x for x in fx.gold() if x.case_id == case.case_id]
        return _filled([x.model_copy(update={"status": "NEEDS_JUDGMENT", "evidence": ev,
                                             "notes": ""}) if x.criterion_id == crit else x
                        for x in labs])  # fmt: skip

    text = nj_rows(fx.CONSERVATIVE, [sup, ref]).replace("conflicting records", "")
    assert any(x.status == "NEEDS_JUDGMENT" for x in _import(text))
    text = nj_rows(fx.CONSERVATIVE, [weak]).replace("conflicting records", "")
    assert any("needs a note" in p for p in _problems(text))
    monkeypatch.setattr(sheets, "RUBRIC_JUDGMENT", (fx.RED,))  # the fixture's red-flag leaf
    text = nj_rows(fx.RED, [weak]).replace("conflicting records", "")
    assert any(x.status == "NEEDS_JUDGMENT" for x in _import(text))


def test_a_relabel_rounds_sheet_holds_its_leaves_each_once_and_no_other():
    case = fx.cases()[0]
    only = [fx.CONSERVATIVE]
    rows = list(csv.DictReader(io.StringIO(sheets.blank_sheet(case, fx.TREE, only))))
    assert [r["criterion_id"] for r in rows] == only
    mine = [x for x in fx.gold() if x.case_id == case.case_id]
    text = _filled([x for x in mine if x.criterion_id in only])
    got = sheets.import_sheet(text, fx.cases(), fx.TREE, "dp", ON, only=only)
    assert {x.criterion_id for x in got} == set(only)
    with pytest.raises(sheets.SheetError, match="isn't labeled in this round"):
        sheets.import_sheet(_filled(mine), fx.cases(), fx.TREE, "dp", ON, only=only)
    with pytest.raises(sheets.SheetError, match="no label for"):  # a full round still needs all
        sheets.import_sheet(text, fx.cases(), fx.TREE, "dp", ON)
