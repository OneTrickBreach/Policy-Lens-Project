"""The canonical renderer (B6.2): deterministic, as of the request date, no personal details,
and a PT summary line whose numbers match the visits (docs/specs/fhir-render.md)."""

import json
import random
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from policylens import config
from policylens.data.synthea import build_modules as m
from policylens.data.synthea import cohort
from policylens.fhir import render
from policylens.schemas import Document
from tests.fixtures.synthea_bundle import (
    ONSET,
    bundle,
    careplan,
    condition,
    med,
    order_date,
    proc,
)

GOLDEN = Path(__file__).parent / "golden" / f"render_v{render.RENDERER_VERSION}.txt"
COHORT = config.DATA_DIR / "synthea" / "output"
LINE = re.compile(
    r"^PT for (?P<reason>.+): (?P<n>\d+) sessions?, (?P<span>.+), (?P<w>\d+) weeks?$", re.M
)


def _render(resources, case_id="c-test"):
    return render.render_case(resources, case_id, order_date(resources))


def _texts(docs):
    return [d.text for d in docs]


def _summary(docs):
    lines = [mm for d in docs for mm in LINE.finditer(d.text)]
    assert len(lines) == 1, [d.text for d in docs]
    return lines[0]


def _parse_span(span: str) -> tuple[date, date]:
    months = {name: i + 1 for i, name in enumerate(render.MONTHS)}

    def one(s, year):
        mon, day = s.split()
        return date(year, months[mon], int(day))

    if " to " not in span:
        mon_day, year = span.rsplit(", ", 1)
        d = one(mon_day, int(year))
        return d, d
    left, right = span.split(" to ")
    r_md, r_year = right.rsplit(", ", 1)
    last = one(r_md, int(r_year))
    if ", " in left:
        l_md, l_year = left.rsplit(", ", 1)
        return one(l_md, int(l_year)), last
    return one(left, last.year), last


def test_same_input_renders_byte_identically_and_order_free():
    res = bundle(visits=11, extra=[med("n1", m.NSAIDS[1], ONSET + timedelta(days=3), "ep")])
    a = _render(res)
    shuffled = list(res)
    random.Random(7).shuffle(shuffled)
    b = _render(shuffled)
    assert [(d.document_id, d.text) for d in a] == [(d.document_id, d.text) for d in b]


def test_render_is_identical_in_a_fresh_process():
    code = ("import json; from tests.fixtures.synthea_bundle import bundle, order_date; "
            "from policylens.fhir.render import render_case; r = bundle(visits=5); "
            "print(json.dumps([d.model_dump(mode='json') for d in "
            "render_case(r, 'c-test', order_date(r))]))")  # fmt: skip
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True, cwd=config.REPO_ROOT).stdout  # fmt: skip
    assert json.loads(out) == [d.model_dump(mode="json") for d in _render(bundle(visits=5))]


@pytest.mark.parametrize(("visits", "gaps", "start", "n", "span", "weeks"), [
    (1, (3, 4), 3, 1, "Jan 8, 2026", 0),
    (2, (7,), 3, 2, "Jan 8 to Jan 15, 2026", 1),  # exactly 7 days
    (2, (6,), 3, 2, "Jan 8 to Jan 14, 2026", 0),  # 6 days: still 0 weeks
    (13, (3, 4), 3, 13, "Jan 8 to Feb 19, 2026", 6),  # 42 days
    (3, (10,), -10, 3, "Dec 26, 2025 to Jan 15, 2026", 2),  # across the year
])  # fmt: skip
def test_pt_summary_line(visits, gaps, start, n, span, weeks):
    res = bundle(visits=visits, gaps=gaps, start_offset=start, order_offset=70)
    if start < 0:  # visits before onset need the episode to start earlier
        res[1] = condition("ep", m.LBP, ONSET + timedelta(days=start - 1))
    line = _summary(_render(res))
    assert line["reason"] == "low back pain"
    assert (int(line["n"]), line["span"], int(line["w"])) == (n, span, weeks)


def test_nothing_after_the_request_and_statuses_as_of_then():
    later = ONSET + timedelta(days=90)
    res = bundle(visits=4, order_offset=20, plan_open=True, extra=[
        proc("late", m.SURGERY_REFERRAL, later, "ep"),
        condition("uti", m.UTI, ONSET - timedelta(days=400), end=ONSET - timedelta(days=390)),
        condition("flu", m.INFLUENZA, ONSET - timedelta(days=5), end=ONSET + timedelta(days=40)),
    ])  # fmt: skip
    texts = "\n".join(_texts(_render(res)))
    assert "Referral to spinal surgeon" not in texts  # dated after the order
    assert re.search(r"Urinary tract infectious disease.*\nOnset: .*\nStatus: resolved on", texts)
    # The flu resolved only after the request date: as of the request it was still active.
    assert re.search(r"Influenza \(SNOMED 6142004\)\.\nOnset: [\d-]+\.\nStatus: active\.", texts)
    assert f"Ongoing as of {order_date(res).isoformat()}." in texts


def test_visits_after_the_request_are_not_counted():
    res = bundle(visits=10, order_offset=12, plan_open=True)  # visits run past the order
    line = _summary(_render(res))
    first, last = _parse_span(line["span"])
    assert last <= order_date(res)
    assert int(line["n"]) == sum(1 for r in res if r["resourceType"] == "Procedure"
                                 and r["code"]["coding"][0]["code"] == m.PT_VISIT["code"]
                                 and date.fromisoformat(r["performedPeriod"]["start"][:10])
                                 <= order_date(res))  # fmt: skip


def test_no_personal_details_and_only_module_resources():
    res = bundle(visits=2, extra=[{"resourceType": "Immunization", "id": "imm"},
                                  {"resourceType": "Observation", "id": "wt",
                                   "code": {"coding": [{"system": "http://loinc.org",
                                                        "code": "29463-7",
                                                        "display": "Body Weight"}]},
                                   "effectiveDateTime": "2026-01-06T09:00:00-05:00",
                                   "valueQuantity": {"value": 70}}])  # fmt: skip
    texts = "\n".join(_texts(_render(res)))
    for personal in ("Testy", "Fixturesson", "Fixture Lane", "Testville"):
        assert personal not in texts
    assert "Body Weight" not in texts and "Immunization" not in texts
    assert texts.startswith("Patient: 76-year-old female.")  # born 1950-03-01, asked 2026-03-06


def test_documents_are_valid_and_versioned(monkeypatch):
    docs = _render(bundle(visits=3))
    for d in docs:
        Document.model_validate(d.model_dump())
        assert d.kind == "fhir_resource" and d.renderer_version == render.RENDERER_VERSION
        assert d.case_id == "c-test" and "/" in d.source
    monkeypatch.setattr(render, "RENDERER_VERSION", render.RENDERER_VERSION + "-bumped")
    again = _render(bundle(visits=3))
    assert {d.document_id for d in docs}.isdisjoint({d.document_id for d in again})


def test_golden_file():
    res = bundle(visits=5, extra=[
        med("n1", m.NSAIDS[0], ONSET + timedelta(days=3), "ep"),
        med("prn", m.ACETAMINOPHEN, ONSET - timedelta(days=300), as_needed=True),
        careplan("wm", m.WEIGHT_MANAGEMENT, ONSET - timedelta(days=200), None, "none",
                 (m.WEIGHT_MANAGEMENT,)),
    ])  # fmt: skip
    got = "\n=====\n".join(f"{d.source}\n{d.text}" for d in _render(res)) + "\n"
    # To change the format on purpose: bump RENDERER_VERSION, rewrite the golden file from
    # `got`, and review its diff in the PR.
    assert GOLDEN.exists(), f"missing {GOLDEN}"
    assert got == GOLDEN.read_text(encoding="utf-8")


@pytest.mark.skipif(not (COHORT / "facts.jsonl").exists(), reason="no generated cohort")
def test_cohort_sweep_pt_lines_match_visits():
    """Every PT summary line in the real cohort states its course's count, dates and weeks."""
    rows = [json.loads(x) for x in (COHORT / "facts.jsonl").read_text("utf-8").splitlines()]
    checked = 0
    for row in rows:
        if row["pt_course"] is None:
            continue
        res = cohort.load(COHORT / row["bundle"])
        docs = render.render_case(res, "c-sweep", date.fromisoformat(row["requested_on"]))
        visits = [date.fromisoformat(v) for v in row["pt_course"]["visits"]]
        lines = [mm for d in docs for mm in LINE.finditer(d.text)
                 if mm["reason"] == row["pt_course"]["reason"].lower()]  # fmt: skip
        assert len(lines) == 1, row["patient_id"]
        line = lines[0]
        first, last = _parse_span(line["span"])
        assert int(line["n"]) == len(visits)
        assert (first, last) == (min(visits), max(visits))
        assert int(line["w"]) == (last - first).days // 7
        checked += 1
    assert checked > 400


def test_history_findings_render_as_history_not_active():
    # v1 rendered "H/O: malignant neoplasm" as "Status: active", and a note then called an old
    # cancer active (Oct 30). A history finding says so.
    res = bundle(visits=2, extra=[condition("hx", m.CANCER_HISTORY, ONSET - timedelta(days=900))])
    text = next(t for t in _texts(_render(res)) if "H/O: malignant neoplasm" in t)
    assert "Status: past history." in text and "active" not in text
    assert text.splitlines()[1].startswith("Recorded: ")
