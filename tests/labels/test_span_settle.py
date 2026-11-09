"""Gold settle Part B: the sheet, and importing filled sheets as adjudicated labels (B7.2)."""

import csv
import io
from datetime import date

import pytest

from policylens.labels import agreement as ag
from policylens.labels import span_settle as ss
from policylens.schemas import GoldLabel, LabeledSpan
from tests.fixtures import pipeline as fx

DAY, ON = date(2026, 11, 1), date(2026, 11, 8)
CASE = fx.cases()[0]
DOC = CASE.documents[0]
CRIT = fx.CONSERVATIVE


def span(start, end, stance="SUPPORTS", support="ENTAILED"):
    return LabeledSpan(span=DOC.span(start, end), stance=stance, support=support)


def lab(who, evidence, status="MET", crit=CRIT, **kw):
    return GoldLabel(case_id=CASE.case_id, criterion_id=crit, status=status,
                     evidence=list(evidence), annotator=who, labeled_on=DAY, **kw)  # fmt: skip


A, B, C = span(0, 10), span(10, 20), span(20, 30)
# deva cites A and B, teja A, ishan A and C: a differing unit.
LABELS = [lab("deva", [A, B]), lab("teja", [A]), lab("ishan", [A, C])]
CASES = {CASE.case_id: CASE}


def filled(rows, labels=LABELS, leaves=("C3",)):
    """The sheet for `leaves`, with each row's filled columns from `rows` (dicts, in order)."""
    sheet = list(csv.DictReader(io.StringIO(ss.sheet(labels, leaves).removeprefix("﻿"))))
    for row, fill in zip(sheet, rows, strict=True):
        row.update(fill)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=ss.COLUMNS)
    w.writeheader()
    w.writerows(sheet)
    return buf.getvalue()


def imported(fill, labels=LABELS):
    return ss.import_sheets([filled([fill], labels)], labels, CASES, fx.RED_FLAGS, ON)


def test_the_sheet_lists_each_labelers_numbered_spans_and_the_kind():
    rows = list(csv.DictReader(io.StringIO(ss.sheet(LABELS, {"C3"}).removeprefix("﻿"))))
    assert [(r["case_id"], r["criterion"], r["status"], r["kind"]) for r in rows] == [
        (CASE.case_id, CRIT, "MET", "differing")]  # fmt: skip
    assert rows[0]["deva_spans"].count("\n") == 1 and rows[0]["deva_spans"].startswith("[1] ")
    assert all(r[c] == "" for r in rows for c in ss.FILLED)
    contained = [lab("deva", [A, B]), lab("teja", [A]), lab("ishan", [B])]
    assert ss.kind(ag.units(contained)[(CASE.case_id, CRIT)], "MET") == "contained"


@pytest.mark.parametrize(
    ("fill", "expected"),
    [
        ({"final_spans": "union"}, [A, B, C]),
        ({"final_spans": "teja"}, [A]),
        ({"final_spans": "Ishan"}, [A, C]),
        ({"final_spans": "custom", "custom_spans": "deva:2, ishan:2"}, [B, C]),
        (
            {"final_spans": "custom", "custom_spans": f"{DOC.document_id} 30-40 SUPPORTS/ENTAILED"},
            [span(30, 40)],
        ),
    ],
)
def test_each_choice_becomes_one_adjudicated_team_label(fill, expected):
    [out] = imported(fill)
    assert out.evidence == expected and out.status == "MET"
    assert out.adjudicated and out.annotator == out.adjudicator == "team"
    assert "deva, teja and ishan" in out.notes and out.labeled_on == ON
    # Once written, the unit is settled and kappa is unchanged.
    after = [*LABELS, out]
    assert ag.to_settle(after)["span_differences"] == []
    assert ag.kappa_report(after) == ag.kappa_report(LABELS)


@pytest.mark.parametrize(
    ("fill", "problem"),
    [
        ({}, "final_spans must be union"),
        ({"final_spans": "everyone"}, "final_spans must be union"),
        ({"final_spans": "teja", "custom_spans": "deva:1"}, "custom_spans is filled"),
        ({"final_spans": "custom"}, "custom needs custom_spans"),
        ({"final_spans": "custom", "custom_spans": "teja:2"}, "names no span of teja's"),
        ({"final_spans": "custom", "custom_spans": "the first sentence"}, "neither"),
        (
            {
                "final_spans": "custom",
                "custom_spans": f"{DOC.document_id} 5-99999 SUPPORTS/ENTAILED",
            },
            "outside",
        ),
        ({"final_spans": "custom", "custom_spans": "deva:2"}, None),  # fine: B alone
        ({"status": "NOT_MET", "final_spans": "union"}, "never changes it"),
    ],
)
def test_a_bad_row_is_refused_with_its_line(fill, problem):
    if problem is None:
        assert imported(fill)[0].evidence == [B]
        return
    with pytest.raises(ss.SpanSettleError, match=problem):
        imported(fill)


def test_a_union_of_one_span_with_two_supports_needs_custom():
    # deva and ishan call A ENTAILED; teja calls the same span NOT_ENTAILED, beside B.
    labels = [lab("deva", [A]), lab("teja", [span(0, 10, support="NOT_ENTAILED"), B]),
              lab("ishan", [A])]  # fmt: skip
    with pytest.raises(ss.SpanSettleError, match="two stances or supports"):
        imported({"final_spans": "union"}, labels)


def test_the_evidence_rules_still_apply():
    with pytest.raises(ss.SpanSettleError, match="MET needs a SUPPORTS/ENTAILED"):
        imported({"final_spans": "custom",
                  "custom_spans": f"{DOC.document_id} 30-40 SUPPORTS/NOT_ENTAILED"})  # fmt: skip


def test_contradicted_is_refused_as_in_gold_v0():
    with pytest.raises(ss.SpanSettleError, match="CONTRADICTED is not used in gold v0"):
        imported({"final_spans": "custom",
                  "custom_spans": f"{DOC.document_id} 30-40 REFUTES/CONTRADICTED"})  # fmt: skip


def test_stage_1_checks_every_settled_span_against_the_case():
    # deva's second span is from another case's document: stage 1 refuses it, whichever way
    # it reaches the label (union, deva, or picked by number).
    other = fx.cases()[1].documents[0]
    stray = LabeledSpan(span=other.span(0, 10), stance="SUPPORTS", support="ENTAILED")
    labels = [lab("deva", [A, stray]), lab("teja", [A]), lab("ishan", [A, C])]
    for fill in ({"final_spans": "union"}, {"final_spans": "deva"},
                 {"final_spans": "custom", "custom_spans": "deva:2"}):  # fmt: skip
        with pytest.raises(ss.SpanSettleError, match="stage 1 refused a span"):
            imported(fill, labels)
    assert imported({"final_spans": "ishan"}, labels)[0].evidence == [A, C]


def test_a_labeler_who_gave_another_status_cant_be_chosen():
    labels = [lab("deva", [A, B]), lab("teja", [A]), lab("ishan", [], status="NOT_DOCUMENTED")]
    adj = lab("team", [A], adjudicated=True, adjudicator="team")
    text = ss.sheet([*labels, adj], set(), reopen=[(CASE.case_id, CRIT)])
    rows = list(csv.DictReader(io.StringIO(text.removeprefix("﻿"))))
    assert rows[0]["kind"] == "adjudicated" and rows[0]["used_now"] == "team"
    rows[0]["final_spans"] = "ishan"
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=ss.COLUMNS)
    w.writeheader()
    w.writerows(rows)
    with pytest.raises(ss.SpanSettleError, match="labeled it NOT_DOCUMENTED"):
        ss.import_sheets([buf.getvalue()], [*labels, adj], CASES, fx.RED_FLAGS, ON)
    # A reopened adjudicated unit takes the union of the labelers who agreed with its status.
    rows[0]["final_spans"] = "union"
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=ss.COLUMNS)
    w.writeheader()
    w.writerows(rows)
    [out] = ss.import_sheets([buf.getvalue()], [*labels, adj], CASES, fx.RED_FLAGS, ON)
    assert out.evidence == [A, B]


def test_only_pending_or_reopened_units_and_each_once():
    settled = [lab("deva", [A]), lab("teja", [A])]  # no span difference
    with pytest.raises(ss.SpanSettleError, match="not a pending span difference"):
        ss.import_sheets([filled([{"final_spans": "union"}])], settled, CASES, fx.RED_FLAGS, ON)
    twice = filled([{"final_spans": "union"}])
    with pytest.raises(ss.SpanSettleError, match="on 2 rows"):
        ss.import_sheets([twice, twice], LABELS, CASES, fx.RED_FLAGS, ON)
    with pytest.raises(ss.SpanSettleError, match="--reopen needs an adjudicated unit"):
        ss.sheet(LABELS, set(), reopen=[(CASE.case_id, CRIT)])


def test_one_bad_row_writes_nothing(tmp_path, monkeypatch):
    out = tmp_path / "dev.jsonl"
    out.write_text("".join(x.model_dump_json() + "\n" for x in LABELS))
    sheet = tmp_path / "s.csv"
    sheet.write_text(filled([{"final_spans": "nobody"}]), encoding="utf-8-sig")
    monkeypatch.setattr(ss, "_dev_cases", lambda: CASES)
    monkeypatch.setattr(ss.sheets, "red_flags_for", lambda tree: list(fx.RED_FLAGS))
    tree = tmp_path / "tree.json"
    tree.write_text(fx.TREE.model_dump_json())
    before = out.read_bytes()
    with pytest.raises(SystemExit, match="refused"):
        ss.main(["--labels", str(out), "--tree", str(tree), "import", "--settled-on",
                 "2026-11-08", str(sheet)])  # fmt: skip
    assert out.read_bytes() == before
    sheet.write_text(filled([{"final_spans": "union"}]), encoding="utf-8-sig")
    ss.main(["--labels", str(out), "--tree", str(tree), "import", "--settled-on", "2026-11-08",
             str(sheet)])  # fmt: skip
    assert len(out.read_text().splitlines()) == 4
