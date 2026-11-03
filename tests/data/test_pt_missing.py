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


# --- choosing sources and writing copies (the command, never run on real data in tests) -----

# Tree v1, as the copies were made with it (Nov 1)
TREE = config.REPO_ROOT / "data" / "criteria" / "criteria_tree.v1.json"
MAP = config.REPO_ROOT / "data" / "manifests" / "concept_map.v1.json"
FLAGS = config.REPO_ROOT / "data" / "criteria" / "red_flags.v1.json"


def _rules():
    from policylens.labels import silver
    from policylens.schemas import CriteriaTree

    tree = CriteriaTree.model_validate_json(TREE.read_text(encoding="utf-8"))
    obj = json.loads(MAP.read_text(encoding="utf-8"))
    flags = json.loads(FLAGS.read_text(encoding="utf-8"))["red_flags"]
    return tree, silver.load_map(obj, tree), silver.load_templates(obj), flags


@pytest.mark.parametrize("concept", ["IMG", "PURPOSE"])
def test_a_source_needs_the_orders_imaging_line_and_clinical_question(concept):
    gc, _, _ = _source()
    assert ptm.eligible(gc.record)
    for status in ("NOT_DOCUMENTED", "NOT_MET"):
        rec = {**gc.record, "status": {**gc.record["status"], concept: status}}
        assert not ptm.eligible(rec)  # C10 or C12 would block the path already


def test_the_draw_is_gold_first_seeded_and_independent_of_file_order():
    gc, _, _ = _source()
    recs = [{**gc.record, "case_id": f"lbp-{i:010x}", "pool": pool}
            for i, pool in enumerate(["silver", "gold"] * 4)]  # fmt: skip
    recs += [{**gc.record, "case_id": "lbp-validation", "partition": "validation"},
             {**gc.record, "case_id": "lbp-holdout0", "partition": "holdout"},
             {**gc.record, "case_id": "lbp-spare0000", "pool": "spare"}]  # fmt: skip
    order = ptm.draw(recs)
    assert [r["pool"] for r in order] == ["gold"] * 4 + ["silver"] * 4
    assert {r["case_id"] for r in order}.isdisjoint({"lbp-validation", "lbp-holdout0",
                                                    "lbp-spare0000"})  # fmt: skip
    assert [r["case_id"] for r in ptm.draw(recs[::-1])] == [r["case_id"] for r in order]
    other = [r["case_id"] for r in ptm.draw(recs, seed="another seed")]
    assert other != [r["case_id"] for r in order] and sorted(other) == sorted(
        r["case_id"] for r in order
    )


def test_silver_reads_the_source_as_approved_and_the_copy_as_missing_only_care():
    gc, res, f = _source()
    tree, leaf_map, templates, flags = _rules()
    copy = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    assert ptm.check_copy(gc.record, copy.record, tree, leaf_map, templates, flags) is None
    still_met = {**copy.record, "status": {**copy.record["status"], "CONS": "MET"},
                 "planted": gc.record["planted"]}  # fmt: skip
    assert "copy reads AUTO_APPROVE" in ptm.check_copy(gc.record, still_met, tree, leaf_map,
                                                       templates, flags)  # fmt: skip
    unsigned = {**gc.record, "status": {**gc.record["status"], "ORD": "NOT_MET"},
                "planted": [p if p["concept"] != "ORD" else {**p, "role": "REFUTING"}
                            for p in gc.record["planted"]]}  # fmt: skip
    assert "source reads ESCALATE" in ptm.check_copy(unsigned, copy.record, tree, leaf_map,
                                                     templates, flags)  # fmt: skip


def test_copies_are_taken_in_draw_order_until_n_and_skips_are_counted():
    gc, res, _ = _source()
    refused = {**gc.record, "partition": "validation"}
    sources = [(gc.case, refused, res), (gc.case, gc.record, res), (gc.case, gc.record, res)]
    made, skipped = ptm.make_copies(sources, 1, lambda s, c: None)
    assert len(made) == 1 and skipped == {"refused by the copy tool": 1}
    made, skipped = ptm.make_copies(sources[1:], 5, lambda s, c: "fails")
    assert made == [] and skipped == {"failed the silver check": 2}


def test_written_files_are_sorted_deterministic_and_record_the_source(tmp_path):
    gc, res, f = _source()
    copy = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    paths = [tmp_path / "cases.jsonl", tmp_path / "records.jsonl", tmp_path / "sources.jsonl"]
    ptm.write_copies([copy], "s1", *paths)
    first = [p.read_bytes() for p in paths]
    ptm.write_copies([copy], "s1", *paths)
    assert [p.read_bytes() for p in paths] == first and all(b.endswith(b"\n") for b in first)
    case = PARequest.model_validate_json(first[0].decode().strip())
    assert case.pool == "adversarial" and case.case_id == copy.case.case_id
    side = json.loads(first[2].decode())
    assert side == {**copy.source, "seed": "s1", "draw_rank": 0}
    assert side["derived_from"] == gc.case.case_id and side["source_pool"] == "gold"
    assert "derived_from" not in first[0].decode()  # provenance stays out of the case


def test_only_the_named_patients_bundles_are_opened(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps({"entry": [{"resource": {"id": "r1"}}]}))
    rows = [
        {"patient_id": "pa", "bundle": "a.json"},
        {"patient_id": "pb", "bundle": "missing.json"},
    ]  # never opened
    facts = tmp_path / "facts.jsonl"
    facts.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert ptm.load_resources(facts, tmp_path, {"pa"}) == {"pa": [{"id": "r1"}]}


def test_the_command_reads_only_dev_test_and_never_a_holdout_path():
    import inspect

    src = inspect.getsource(ptm.main)
    assert 'dev_path("dev-test")' in src and 'record_path("dev-test")' in src
    assert "holdout" not in src.lower()
