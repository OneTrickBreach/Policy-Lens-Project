"""Silver labels (B7.1) on the pipeline fixture: generation records are built from the
fixture's gold spans, so the silver labels derived from them must equal that gold."""

import json
from datetime import date

import pytest

from policylens import config
from policylens.data import cases as case_io
from policylens.labels import silver
from tests.fixtures import pipeline as fx

LEAF_MAP = {"tree_version": "v0", "leaves": {fx.RED: "RF", fx.CONSERVATIVE: "CONS",
                                             fx.RADICULAR: "EXAM"}}  # fmt: skip
CONCEPT = {fx.RED: "RF", fx.CONSERVATIVE: "CONS", fx.RADICULAR: "EXAM"}
ROLE = {"SUPPORTS": "SUPPORTING", "REFUTES": "REFUTING"}
DAY = date(2026, 10, 30)


def _silver_cases():
    return [c.model_copy(update={"pool": "silver"}) for c in fx.cases()]


def _records(cases=None):
    """One generation record per fixture case, planting exactly the fixture's gold spans."""
    by_id = {c.case_id: c for c in cases or _silver_cases()}
    out = []
    for cid, (_, criteria) in fx.CASES.items():
        docs = by_id[cid].documents
        status, planted = {"TX": "NOT_DOCUMENTED", "ORD": "NOT_DOCUMENTED"}, []
        for crit, (st, spans) in criteria.items():
            contradiction = st == "NEEDS_JUDGMENT"
            # A contradiction's intended status is the record's truth: here, NOT_MET.
            status[CONCEPT[crit]] = "NOT_MET" if contradiction else st
            for i, quote, stance in spans:
                start = docs[i].text.index(quote)
                planted.append(
                    {
                        "concept": CONCEPT[crit],
                        "document_id": docs[i].document_id,
                        "start_char": start,
                        "end_char": start + len(quote),
                        "quote": quote,
                        "role": ROLE[stance],
                        "template_id": None,
                        "injection": "CONTRADICTION" if contradiction else "NONE",
                    }
                )
        out.append({"case_id": cid, "planted": planted, "status": status,
                    "generated_on": DAY.isoformat(),
                    "facts": {"red_flags": ["cauda_equina"] if cid == "fx-04-red-flag" else []},
                    "generator": {"model": "google/gemma-4-31b-it", "prompt_version": "notes-v6",
                                  "seed": "7", "renderer_version": "2"}})  # fmt: skip
    return out


def _view(labels):
    return {(x.case_id, x.criterion_id): (x.status, sorted((e.span.quote, e.stance, e.support)
                                                         for e in x.evidence))
            for x in labels}  # fmt: skip


def _map():
    return silver.load_map(LEAF_MAP, fx.TREE)


def test_silver_labels_equal_the_gold_they_were_planted_from():
    cases = _silver_cases()
    _, labels = silver.build(_records(cases), cases, fx.TREE, _map())
    got, want = _view(labels), _view(fx.gold())
    assert got == want
    assert got[("fx-07-contradiction", fx.CONSERVATIVE)][0] == "NEEDS_JUDGMENT"
    assert got[("fx-05-silent", fx.CONSERVATIVE)][0] == "NOT_DOCUMENTED"  # never NOT_MET
    assert {x.annotator for x in labels} == {"silver:notes-v6"}
    assert {x.labeled_on for x in labels} == {DAY}


def test_manifests_pass_check_manifest_and_keep_roles():
    cases = _silver_cases()
    ms, _ = silver.build(_records(cases), cases, fx.TREE, _map())
    assert len(ms) == len(cases)
    fx07 = next(m for m in ms if m.case_id == "fx-07-contradiction")
    cons = next(c for c in fx07.criteria if c.criterion_id == fx.CONSERVATIVE)
    assert cons.intended_status == "NOT_MET"
    assert sorted(p.role for p in cons.planted) == ["REFUTING", "SUPPORTING"]


def test_roles_map_to_stance_and_support():
    cases = _silver_cases()
    recs = _records(cases)
    r = next(x for x in recs if x["case_id"] == "fx-02-near-miss")
    near = next(p for p in r["planted"] if p["concept"] == "CONS")
    r["planted"].append(dict(near, role="NEAR_MISS", injection="NEAR_MISS",
                             template_id="NM-CONS-01"))  # fmt: skip
    r["planted"].append(dict(near, role="DISTRACTOR"))
    _, labels = silver.build([r], [c for c in cases if c.case_id == r["case_id"]], fx.TREE,
                             _map())  # fmt: skip
    ev = next(x for x in labels if x.criterion_id == fx.CONSERVATIVE).evidence
    assert sorted((e.stance, e.support) for e in ev) == [("REFUTES", "ENTAILED"),
                                                         ("SUPPORTS", "NOT_ENTAILED")]  # fmt: skip


def test_switching_the_rule_changes_only_the_contradiction():
    cases = _silver_cases()
    _, default = silver.build(_records(cases), cases, fx.TREE, _map())
    ms, _ = silver.build(_records(cases), cases, fx.TREE, _map())
    by_id = {c.case_id: c for c in cases}
    never = [
        lab
        for m in ms
        for lab in silver.silver_labels(m, fx.TREE, by_id[m.case_id], DAY,
                                        rule=lambda c, leaf: False)
    ]  # fmt: skip
    diff = {(a.case_id, a.criterion_id) for a, b in zip(default, never, strict=True)
            if a.status != b.status}  # fmt: skip
    assert diff == {("fx-07-contradiction", fx.CONSERVATIVE)}


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda m: m.update(tree_version="v1"), "not v0"),
        (lambda m: m["leaves"].pop(fx.RADICULAR), "no concept settles"),
        (lambda m: m["leaves"].update({"C2.no_red_flag_path": "RF"}), "not a leaf"),
        (lambda m: m["leaves"].update({fx.RED: "PAIN"}), "unknown concept"),
        (lambda m: m["leaves"].update({"C9.nope": "RF"}), "not in the tree"),
    ],
)
def test_a_bad_map_is_refused(change, match):
    m = json.loads(json.dumps(LEAF_MAP))
    change(m)
    with pytest.raises(silver.SilverError, match=match):
        silver.load_map(m, fx.TREE)


def test_a_drifted_offset_is_refused():
    cases = _silver_cases()
    recs = _records(cases)
    recs[0]["planted"][0]["start_char"] += 1
    recs[0]["planted"][0]["end_char"] += 1  # same length, wrong place: stage 1 catches it
    with pytest.raises(silver.SilverError, match="planted span offset_mismatch"):
        silver.build(recs, cases, fx.TREE, _map())


def test_a_span_whose_offsets_dont_fit_its_quote_is_reported_not_raised():
    cases = _silver_cases()
    recs = _records(cases)
    recs[0]["planted"][0]["start_char"] += 1
    with pytest.raises(silver.SilverError, match="malformed record"):
        silver.build(recs, cases, fx.TREE, _map())


def test_a_one_sided_contradiction_is_refused():
    cases = _silver_cases()
    recs = _records(cases)
    r = next(x for x in recs if x["case_id"] == "fx-07-contradiction")
    refuting_side = [p for p in r["planted"] if p["injection"] == "CONTRADICTION"
                     and p["role"] == "REFUTING"]  # fmt: skip
    r["planted"] = [p for p in r["planted"] if p not in refuting_side]
    with pytest.raises(silver.SilverError, match="a contradiction needs"):
        silver.build(recs, cases, fx.TREE, _map())


def test_a_status_rule_break_is_refused():
    cases = _silver_cases()
    recs = _records(cases)
    r = next(x for x in recs if x["case_id"] == "fx-01-clean")
    r["status"]["RF"] = "NOT_DOCUMENTED"  # but it plants a refuting screen
    with pytest.raises(silver.SilverError, match="NOT_DOCUMENTED has a settling span"):
        silver.build(recs, cases, fx.TREE, _map())


def test_gold_pool_cases_get_manifests_but_no_silver_labels():
    cases = fx.cases()  # gold pool
    ms, labels = silver.build(_records(cases), cases, fx.TREE, _map())
    assert len(ms) == len(cases) and labels == []


def test_a_record_without_a_date_needs_the_fallback():
    cases = _silver_cases()
    recs = _records(cases)
    for r in recs:
        del r["generated_on"]
    with pytest.raises(silver.SilverError, match="--generated-on"):
        silver.build(recs, cases, fx.TREE, _map())
    _, labels = silver.build(recs, cases, fx.TREE, _map(), fallback=DAY)
    assert {x.labeled_on for x in labels} == {DAY}


def test_a_record_without_its_case_is_refused():
    cases = _silver_cases()
    with pytest.raises(silver.SilverError, match="no case"):
        silver.build(_records(cases), cases[1:], fx.TREE, _map())


def test_output_is_sorted_and_lf(tmp_path):
    cases = _silver_cases()
    _, labels = silver.build(_records(cases), cases, fx.TREE, _map())
    key = lambda x: (x.case_id, x.criterion_id)  # noqa: E731
    p = silver.write_jsonl(tmp_path / "s.jsonl", labels[::-1], key)
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    assert [(r["case_id"], r["criterion_id"]) for r in rows] == sorted(
        (r["case_id"], r["criterion_id"]) for r in rows
    )
    assert b"\r" not in p.read_bytes()


def test_holdout_outputs_are_the_guarded_paths():
    # compared, never opened (D-029)
    assert case_io.holdout_path().parent == config.CASES_HOLDOUT_DIR
    assert config.SILVER_DEV.name == "silver_dev.jsonl"
    assert silver.DEV_PARTITIONS == ("train", "validation", "dev-test")
