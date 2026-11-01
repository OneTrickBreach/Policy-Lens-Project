"""Template disjointness (B8.2; docs/specs/template-disjointness.md): the final catalog's version
and hash, the check on the committed dev records, the wording-leak scan, and the person-run
holdout check, which is tested on files in tmp_path only."""

import json
import re
from dataclasses import replace

import pytest

from policylens.config import REPO_ROOT
from policylens.data import cases as case_io
from policylens.data.notes import disjoint as dj
from policylens.data.notes import generate as g
from policylens.data.notes import templates as tpl

DEV = ("train", "validation", "dev-test")
TAXONOMY = REPO_ROOT / "docs" / "difficulty-taxonomy.md"


# --- the final catalog -------------------------------------------------------------------------


def test_the_catalog_matches_its_pinned_version_and_hash():
    assert tpl.catalog_sha256() == tpl.CATALOG_SHA256, (
        "the catalog changed: bump CATALOG_VERSION and CATALOG_SHA256 together, in templates.py "
        "and docs/difficulty-taxonomy.md"
    )
    text = TAXONOMY.read_text(encoding="utf-8")
    assert f'CATALOG_VERSION = "{tpl.CATALOG_VERSION}"' in text and tpl.CATALOG_SHA256 in text


@pytest.mark.parametrize("field", ["id", "concept", "family", "pattern", "gold", "partition",
                                   "status"])  # fmt: skip
def test_any_field_but_the_predicate_changes_the_hash(field):
    first = tpl.CATALOG[0]
    edited = (replace(first, **{field: getattr(first, field) + "x"}), *tpl.CATALOG[1:])
    assert tpl.catalog_sha256(edited) != tpl.CATALOG_SHA256
    same = (replace(first, requires=lambda r: False), *tpl.CATALOG[1:])
    assert tpl.catalog_sha256(same) == tpl.CATALOG_SHA256
    assert tpl.catalog_sha256(tuple(reversed(tpl.CATALOG))) == tpl.CATALOG_SHA256


# --- the record check --------------------------------------------------------------------------


def _tid(partition, kind="NM"):
    return next(t.id for t in tpl.CATALOG if t.partition == partition and t.status == "active"
                and t.id.startswith(kind))  # fmt: skip


def _record(partition="dev-test", planted=(), near_miss=()):
    return {"case_id": "lbp-x", "partition": partition, "near_miss": list(near_miss),
            "planted": [{"template_id": t, "injection": inj, "quote": q}
                        for t, inj, q in planted]}  # fmt: skip


def test_a_record_using_only_its_own_partitions_templates_passes():
    own = _tid("dev-test")
    r = _record(planted=[(own, "NEAR_MISS", "q"), (None, "NONE", "q2")], near_miss=[own])
    assert dj.record_problems(r) == []


def test_the_record_check_names_each_break():
    assert dj.record_problems(_record(planted=[(_tid("holdout"), "NEAR_MISS", "q")])) == [
        "a holdout template"]  # fmt: skip
    assert dj.record_problems(_record(near_miss=[_tid("train")])) == ["a train template"]
    assert dj.record_problems(_record(planted=[("NM-XX-99", "NEAR_MISS", "q")])) == [
        "a template outside the catalog"]  # fmt: skip
    assert dj.record_problems(_record(planted=[(None, "NEAR_MISS", "q")])) == [
        "a near-miss span without a template"]  # fmt: skip
    failed = dj.check_records([_record(planted=[(_tid("holdout"), "NEAR_MISS", "q")] * 2),
                               _record()])  # fmt: skip
    assert failed == {"a holdout template": 1}  # counted once per record


def test_an_inactive_template_is_named(monkeypatch):
    own = _tid("dev-test")
    monkeypatch.setitem(tpl.BY_ID, own, replace(tpl.BY_ID[own], status="retired"))
    assert dj.record_problems(_record(near_miss=[own])) == ["an inactive template"]


def test_every_committed_dev_record_uses_only_its_own_partitions_templates():
    # So no holdout template appears anywhere in dev (B8.2), and every near-miss has a template.
    for p in DEV:
        records = dj._records(g.record_path(p))
        assert records and {r["partition"] for r in records} == {p}
        assert dj.check_records(records) == {}, p


def test_no_dev_test_template_quote_is_written_again_in_a_tuning_partition():
    notes = {cid: t for p in dj.TUNING
             for cid, t in dj.note_texts(dj._lines(case_io.dev_path(p))).items()}  # fmt: skip
    quotes = dj.templated_quotes(dj._records(g.record_path("dev-test")))
    assert quotes and not [m for m in dj.leaks(quotes, notes) if m.exact]


# --- the wording-leak scan ---------------------------------------------------------------------

QUOTE = "Started physical therapy last week and has had one session so far."


def test_the_scan_finds_exact_and_close_matches_and_skips_short_quotes():
    notes = {"lbp-a": [f"Seen today. {QUOTE} Plan as before."],
             "lbp-b": ["Started physical therapy last week and has had one visit so far."],
             "lbp-c": ["Pain is unchanged since the last visit and sleep is poor."]}  # fmt: skip
    found = dj.leaks([("NM-1", QUOTE), ("NEG-1", "No fever.")], notes)
    assert [(m.case_id, m.exact) for m in found] == [("lbp-a", True), ("lbp-b", False)]
    assert found[1].score >= dj.CLOSE and found[1].template_id == "NM-1"
    assert dj.leaks([("NEG-1", "No fever.")], {"lbp-a": ["No fever."]}) == []


def test_the_scan_keeps_the_best_match_per_case():
    notes = {"lbp-a": [QUOTE, "Started physical therapy last week and has had one visit so far."]}
    [m] = dj.leaks([("NM-1", QUOTE)], notes)
    assert m.exact and m.score == 1.0


def test_only_generated_notes_are_scanned():
    case = {"case_id": "lbp-a", "documents": [
        {"kind": "note", "source": "pcp_visit", "text": "visit"},
        {"kind": "note", "source": "imaging_order", "text": "order"},
        {"kind": "fhir_resource", "source": "Procedure", "text": "record"}]}  # fmt: skip
    assert dj.note_texts([json.dumps(case)]) == {"lbp-a": ["visit"]}


# --- the dev report and the person-run holdout check (tmp_path only) ---------------------------


def _write(tmp_path, partition, records, notes):
    rp, cp = tmp_path / f"{partition}.rec.jsonl", tmp_path / f"{partition}.cases.jsonl"
    rp.write_text("".join(json.dumps(r) + "\n" for r in records))
    cp.write_text(
        "".join(
            json.dumps(
                {"case_id": cid, "documents": [{"kind": "note", "source": "pcp_visit", "text": t}]}
            )
            + "\n"
            for cid, t in notes.items()
        )
    )
    return rp, cp


def _dev_files(tmp_path, leak=False):
    own = _tid("dev-test")
    rec = dict(_record(planted=[(own, "NEAR_MISS", QUOTE)]), case_id="lbp-dt")
    paths = {"dev-test": _write(tmp_path, "dev-test", [rec], {"lbp-dt": QUOTE})}
    for p in dj.TUNING:
        text = QUOTE if leak and p == "train" else "Pain is unchanged since the last visit today."
        paths[p] = _write(tmp_path, p, [dict(_record(p), case_id=f"lbp-{p}")], {f"lbp-{p}": text})
    return {p: r for p, (r, _) in paths.items()}, {p: c for p, (_, c) in paths.items()}


def test_the_dev_report_passes_clean_files_and_fails_on_an_exact_duplicate(tmp_path):
    said = []
    assert dj.dev_report(*_dev_files(tmp_path), out=said.append) == 0
    assert said[0] == "records: 3, failed checks: none" and "0 exact duplicates" in said[1]
    said = []
    assert dj.dev_report(*_dev_files(tmp_path, leak=True), out=said.append) == 1
    assert "1 exact duplicates" in said[1] and QUOTE in said[2]  # dev text may be listed


def _holdout_files(tmp_path, template=None, leak=False):
    tid = template or _tid("holdout")
    rec = dict(_record("holdout", planted=[(tid, "NEAR_MISS", QUOTE)]), case_id="lbp-h1")
    rp = tmp_path / "hold" / "generation.jsonl"
    rp.parent.mkdir()
    rp.write_text(json.dumps(rec) + "\n")
    _, cp = _write(tmp_path, "train", [], {"lbp-tr": QUOTE if leak else "Unrelated words here."})
    return rp, [cp], tid


OFFLINE = {}


def test_the_holdout_check_refuses_inside_claude_code(tmp_path):
    rp, cps, _ = _holdout_files(tmp_path)
    with pytest.raises(SystemExit, match="your own terminal"):
        dj.holdout_report(rp, cps, environ={"CLAUDECODE": "1"})


def test_the_holdout_check_prints_counts_only(tmp_path):
    rp, cps, tid = _holdout_files(tmp_path, leak=True)
    said = []
    assert dj.holdout_report(rp, cps, environ=OFFLINE, out=said.append) == 1
    joined = "\n".join(said)
    assert "1 exact duplicates" in joined and "every template from holdout's catalog: yes" in joined
    assert not any(x in joined for x in ("lbp-", tid, "physical therapy"))


def test_the_holdout_check_fails_on_a_template_from_another_partition(tmp_path):
    rp, cps, tid = _holdout_files(tmp_path, template=_tid("dev-test"))
    said = []
    assert dj.holdout_report(rp, cps, environ=OFFLINE, out=said.append) == 1
    assert "a dev-test template" in said[0] and "catalog: no" in said[0] and tid not in said[0]


def test_the_holdout_check_refuses_records_of_another_partition(tmp_path):
    rp, cps, _ = _holdout_files(tmp_path)
    rp.write_text(json.dumps(_record("train")) + "\n")
    with pytest.raises(SystemExit, match="another partition"):
        dj.holdout_report(rp, cps, environ=OFFLINE)


def test_the_holdout_command_takes_its_paths_from_config(monkeypatch):
    seen = {}
    monkeypatch.setattr(dj, "holdout_report", lambda *a, **k: seen.setdefault("a", a) and 0)
    dj.main(["holdout"])
    assert seen["a"][0] == g.record_path("holdout")
    assert seen["a"][1] == [case_io.dev_path(p) for p in DEV]
    assert all("holdout" not in str(p) for p in seen["a"][1])


def test_the_module_names_no_holdout_path():
    src = (REPO_ROOT / "policylens" / "data" / "notes" / "disjoint.py").read_text()
    assert not re.search(r"data/(cases/)?holdout|holdout\.jsonl", src)
