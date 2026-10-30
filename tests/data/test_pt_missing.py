"""PT-missing copies (B10.1, first part): fixture cases only, built through the real
generator with a fake client (no LLM call, no real case, never the holdout)."""

import json
import re
from datetime import timedelta

import pytest

from policylens import config
from policylens.data import pt_missing as ptm
from policylens.data import splits
from policylens.data.notes import generate as g
from policylens.data.notes import injections as inj
from policylens.data.notes import templates as tpl
from policylens.data.synthea import build_modules as m
from policylens.data.synthea import cohort
from policylens.schemas import PARequest
from tests.data.test_notes import FakeClient
from tests.fixtures.synthea_bundle import ONSET, bundle, med, proc

DOC = config.REPO_ROOT / "docs" / "difficulty-taxonomy.md"
CARE_SENTENCE = "She completed six weeks of physical therapy without relief."
KEEP = ["Continues statin therapy for cholesterol.", "PT/INR was normal last spring.",
        "Exercise tolerance is good."]  # fmt: skip


def _source(partition="dev-test", visits=13):
    res = bundle(visits=visits, order_offset=70, extra=[
        med("n1", m.NSAIDS[1], ONSET + timedelta(days=3), "ep"),
        proc("ref", m.SURGERY_REFERRAL, ONSET + timedelta(days=60), "ep")])  # fmt: skip
    f = cohort.facts(res)
    rec = tpl.record(f, res)
    hard = {"hard": [], "near_miss": []}
    for i in range(200):  # a case ID whose plan writes a red-flag screen (RF NOT_MET)
        a = splits.Assignment("p1", f"lbp-{i:010x}", "uncomplicated", partition, "gold", 0)
        plan = inj.plan_case(a, rec, hard, [], g.SEED)
        if plan.status["RF"] == "NOT_MET":
            break
    body = {
        k: [
            f"{k.title()} note for low back pain.",
            *KEEP,
            "Routine neutral detail follows here as filler text. " * 25,
        ]
        for k in plan.notes
    }
    spans = []
    for it in plan.items:
        if it.note in ("record", "order"):
            continue
        s = CARE_SENTENCE if it.concept == "CONS" else f"Planted sentence {it.id} about the case."
        body[it.note].append(s)
        spans.append({"id": it.id, "note": it.note, "quote": s})
    dates = {"visit": f.requested_on, "prior": f.onset, "pt": f.pt_course.visits[-1]}
    answer = json.dumps({"notes": [{"type": k, "date": str(dates[k]), "text": " ".join(v)}
                                   for k, v in body.items()], "spans": spans})  # fmt: skip
    gc = g.generate_case(a, res, f, hard, client=FakeClient([answer]))
    return gc, res, f


def test_copy_has_no_conservative_care_and_keeps_other_text():
    gc, res, f = _source()
    copy = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    PARequest.model_validate(copy.case.model_dump())
    for d in copy.case.documents:
        if d.kind == "note" or d.source.split("/")[0] in ptm.CARE_TYPES:
            assert not ptm.mentions_care(d.text), d.source
        assert "PT for " not in d.text
    notes = " ".join(d.text for d in copy.case.documents if d.kind == "note")
    assert CARE_SENTENCE not in notes
    for kept in KEEP:  # not conservative care: never removed
        assert kept in notes


def test_other_evidence_relocated_verbatim_and_statuses():
    gc, res, f = _source()
    copy = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    docs = {d.document_id: d for d in copy.case.documents}
    assert copy.record["status"]["CONS"] == "NOT_DOCUMENTED"
    for c in ("RF", "TX", "ORD", "EXAM"):
        assert copy.record["status"][c] == gc.record["status"][c]
    assert not [p for p in copy.record["planted"] if p["concept"] == "CONS"]
    assert {p["concept"] for p in copy.record["planted"]} >= {"RF", "TX", "ORD", "EXAM"}
    for p in copy.record["planted"]:
        assert docs[p["document_id"]].text[p["start_char"] : p["end_char"]] == p["quote"]


def test_partition_pool_ids_and_provenance_stay_out_of_the_case():
    gc, res, f = _source()
    copy = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    assert copy.case.pool == "adversarial" and copy.case.split == "dev"
    assert copy.record["partition"] == "dev-test" == copy.source["partition"]
    assert copy.case.patient_id == gc.case.patient_id
    assert copy.case.case_id != gc.case.case_id and re.fullmatch(r"lbp-[0-9a-f]{10}",
                                                                 copy.case.case_id)  # fmt: skip
    case_json = copy.case.model_dump_json()
    for leak in (ptm.TRANSFORM, gc.case.case_id, "ptx", "derived"):
        assert leak not in case_json
    assert copy.source["derived_from"] == gc.case.case_id


def test_deterministic():
    gc, res, f = _source()
    a = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    b = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    assert a.case.model_dump_json() == b.case.model_dump_json() and a.record == b.record


def test_ineligible_sources_are_refused():
    gc, res, f = _source(partition="validation")
    with pytest.raises(ptm.NotEligible, match="eligible"):
        ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    gc, res, f = _source(visits=4)  # under 4 weeks: CONS NOT_MET, nothing to remove
    with pytest.raises(ptm.NotEligible):
        ptm.make_copy(gc.case, gc.record, res, f.requested_on)


def test_lexicon_catches_every_care_template_and_spares_exclusions():
    rows = re.findall(r"^\| `((?:NM-CONS|VD)-\d+)` \| CONS \| `[^`]+` \| [^|]*\(\"([^\"]+)\"\)",
                      DOC.read_text(encoding="utf-8"), re.M)  # fmt: skip
    assert len(rows) >= 20
    for tid, example in rows:
        assert ptm.mentions_care(example), (tid, example)
    for kept in KEEP + ["Continues radiation therapy.", "A therapeutic dose was given."]:
        assert not ptm.mentions_care(kept), kept


def test_drop_care_sentences_is_exact():
    text = "Back pain for weeks. Did PT twice. Sleeps well.\nNaproxen helps a bit. Walks daily.\n"
    assert ptm.drop_care_sentences(text) == "Back pain for weeks. Sleeps well.\nWalks daily.\n"
