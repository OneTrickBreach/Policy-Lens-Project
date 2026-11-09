"""The silver audit (B8.1; docs/specs/silver-audit.md): the seeded sample and its checker pairs,
the export, verdict import and its refusals, settling, and the report's pass line. Fixture cases
and tmp_path only; dev silver only (D-008)."""

import csv
import io
import json
import re
from datetime import date

import pytest

from policylens.config import REPO_ROOT
from policylens.labels import audit as au
from tests.fixtures import pipeline as fx

CHECKERS = ("ta", "tb", "tc")
DAY = date(2026, 11, 1)


def _world(n=(120, 40, 40)):
    return {p: [f"lbp-{p[:3]}{i:05d}" for i in range(k)]
            for p, k in zip(au.PARTITIONS, n, strict=True)}  # fmt: skip


# --- sample --------------------------------------------------------------------------------


def test_the_sample_is_80_seeded_train_cases_by_default():
    # 80 is 20% of all ~400 silver; train only, since dev-test stays unread until configurations
    # are frozen and validation's templates are the gold validation cases' too
    plan = au.make_plan(_world(), CHECKERS)
    by = [x["partition"] for x in plan["cases"]]
    assert len(by) == au.SAMPLE == 80 and set(by) == {"train"}
    shuffled = {p: list(reversed(ids)) for p, ids in _world().items()}
    assert au.make_plan(shuffled, CHECKERS) == plan  # by hash, not by file order
    assert au.make_plan(_world(), CHECKERS, seed="other")["cases"] != plan["cases"]
    assert "dev silver only" in plan["scope"] and "D-008" in plan["scope"]


def test_other_partitions_share_the_sample_in_proportion_and_too_few_cases_refuse():
    plan = au.make_plan(_world(), CHECKERS, partitions=("train", "validation"))
    by = [x["partition"] for x in plan["cases"]]
    assert (by.count("train"), by.count("validation")) == (60, 20)  # 120:40
    with pytest.raises(au.AuditError, match="hold 40"):
        au.make_plan(_world(), CHECKERS, partitions=("dev-test",))
    with pytest.raises(au.AuditError, match="dev silver only"):
        au.make_plan(_world(), CHECKERS, partitions=("holdout",))


def test_cases_go_to_the_three_pairs_in_turn():
    plan = au.make_plan(_world(), CHECKERS)
    pairs = [tuple(x["checkers"]) for x in plan["cases"]]
    assert pairs[:3] == [("ta", "tb"), ("ta", "tc"), ("tb", "tc")]
    assert {p: pairs.count(p) for p in set(pairs)} == {("ta", "tb"): 27, ("ta", "tc"): 27,
                                                       ("tb", "tc"): 26}  # fmt: skip
    assert [len(au.assigned(plan, h)) for h in CHECKERS] == [54, 53, 53]


@pytest.mark.parametrize("checkers", [("ta", "tb"), ("ta", "ta", "tb"), ("ta", "tb", "Full Name")])
def test_bad_checkers_are_refused(checkers):
    with pytest.raises(au.AuditError):
        au.make_plan(_world(), checkers)


def test_holdout_silver_is_never_sampled():
    with pytest.raises(au.AuditError, match="dev silver only"):
        au.make_plan({**_world(), "holdout": ["lbp-hol00001"]}, CHECKERS)


def test_an_existing_plan_is_not_overwritten(tmp_path):
    path = tmp_path / "plan.json"
    au.write_plan({"x": 1}, path)
    with pytest.raises(au.AuditError, match="--replace"):
        au.write_plan({"x": 2}, path)
    au.write_plan({"x": 2}, path, replace=True)
    assert json.loads(path.read_text()) == {"x": 2}


# --- export and import, on the fixture cases -------------------------------------------------


def _cases():
    return [c.model_copy(update={"pool": "silver"}) for c in fx.cases()]


def _silver():
    return [x.model_copy(update={"annotator": "silver:notes-v6"}) for x in fx.gold()]


def _plan():
    ids = [c.case_id for c in _cases()]
    return {
        "scope": "dev silver only",
        "checkers": list(CHECKERS),
        "cases": [
            {"case_id": ids[0], "partition": "train", "checkers": ["ta", "tb"]},
            {"case_id": ids[1], "partition": "dev-test", "checkers": ["ta", "tc"]},
        ],
    }


def test_export_writes_each_checkers_charts_and_sheets(tmp_path):
    counts = au.export(_plan(), _cases(), _silver(), fx.TREE, tmp_path)
    assert counts == {"ta": 2, "tb": 1, "tc": 1}
    cid = _plan()["cases"][0]["case_id"]
    rows = list(csv.DictReader(io.StringIO((tmp_path / "tb" / f"{cid}.audit.csv").read_text())))
    assert [r["criterion_id"] for r in rows] == [lf.id for lf in fx.TREE.leaves()]
    silver = {x.criterion_id: x for x in _silver() if x.case_id == cid}
    for r in rows:
        assert r["silver_status"] == silver[r["criterion_id"]].status
        assert r["verdict"] == r["correct_status"] == r["note"] == ""
        for e in silver[r["criterion_id"]].evidence:
            assert (
                f"{e.stance}/{e.support}" in r["silver_evidence"]
                and e.span.quote in r["silver_evidence"]
            )
    assert (tmp_path / "tb" / f"{cid}.md").read_text().startswith(f"# Case {cid}")


def test_export_refuses_a_gold_or_holdout_case_and_a_missing_silver_label(tmp_path):
    cases, plan = _cases(), _plan()
    gold = [cases[0].model_copy(update={"pool": "gold"}), *cases[1:]]
    with pytest.raises(au.AuditError, match="not a silver dev case"):
        au.export(plan, gold, _silver(), fx.TREE, tmp_path)
    hold = [cases[0].model_copy(update={"split": "holdout"}), *cases[1:]]
    with pytest.raises(au.AuditError, match="not a silver dev case"):
        au.export(plan, hold, _silver(), fx.TREE, tmp_path)
    some = [x for x in _silver() if not (x.case_id == cases[1].case_id
                                         and x.criterion_id == fx.RED)]  # fmt: skip
    with pytest.raises(au.AuditError, match="no silver label"):
        au.export(plan, cases, some, fx.TREE, tmp_path)
    assert not list(tmp_path.iterdir())  # refused before writing


def _filled(tmp_path, checker="ta", edit=None):
    au.export(_plan(), _cases(), _silver(), fx.TREE, tmp_path)
    text = ""
    for cid in au.assigned(_plan(), checker):
        rows = list(csv.DictReader(io.StringIO((tmp_path / checker / f"{cid}.audit.csv")
                                               .read_text())))  # fmt: skip
        for r in rows:
            r["verdict"] = "OK"
            if edit:
                edit(r)
        buf = io.StringIO()
        w = csv.DictWriter(buf, au.COLUMNS, lineterminator="\n")
        if not text:
            w.writeheader()
        w.writerows(rows)
        text += buf.getvalue()
    return text


def test_a_filled_sheet_imports_as_verdict_rows(tmp_path):
    rows = au.import_sheet(_filled(tmp_path), _plan(), "ta", _silver(), fx.TREE, on=DAY)
    assert len(rows) == 2 * len(fx.TREE.leaves())
    assert {(r["checker"], r["verdict"], r["correct_status"], r["audited_on"]) for r in rows} == {
        ("ta", "OK", None, "2026-11-01")}  # fmt: skip


def _other(r):
    return "NEEDS_JUDGMENT" if r["silver_status"] != "NEEDS_JUDGMENT" else "MET"


def _wrong(r):
    if r["criterion_id"] == fx.RED:
        r["verdict"], r["note"] = "WRONG_STATUS", "chart says otherwise"
        r["correct_status"] = _other(r)


def test_a_wrong_status_names_the_right_one(tmp_path):
    rows = au.import_sheet(_filled(tmp_path, edit=_wrong), _plan(), "ta", _silver(), fx.TREE)
    assert {r["verdict"] for r in rows if r["criterion_id"] == fx.RED} == {"WRONG_STATUS"}


@pytest.mark.parametrize(
    ("edit", "problem"),
    [
        (lambda r: r.update(verdict="FINE"), "verdict must be one of"),
        (lambda r: r.update(verdict="WRONG_STATUS", note="x"), "names a correct status"),
        (lambda r: r.update(verdict="WRONG_EVIDENCE"), "needs a note"),
        (lambda r: r.update(correct_status=_other(r)), "is a WRONG_STATUS"),
        (lambda r: r.update(silver_status="MET" if r["silver_status"] != "MET" else "NOT_MET"),
         "silver changed since export"),
    ],
)  # fmt: skip
def test_bad_verdicts_are_refused(tmp_path, edit, problem):
    with pytest.raises(au.AuditError, match=problem):
        au.import_sheet(_filled(tmp_path, edit=edit), _plan(), "ta", _silver(), fx.TREE)


def test_a_case_that_isnt_the_checkers_or_a_missing_leaf_is_refused(tmp_path):
    with pytest.raises(au.AuditError, match="not one of tb's audit cases"):
        au.import_sheet(_filled(tmp_path, "ta"), _plan(), "tb", _silver(), fx.TREE)
    with pytest.raises(au.AuditError, match="not a checker"):
        au.import_sheet(_filled(tmp_path, "ta"), _plan(), "zz", _silver(), fx.TREE)
    short = "\n".join(_filled(tmp_path, "ta").splitlines()[:-1]) + "\n"
    with pytest.raises(au.AuditError, match="every audited leaf exactly once"):
        au.import_sheet(short, _plan(), "ta", _silver(), fx.TREE)


def test_merge_is_keyed_sorted_and_idempotent(tmp_path):
    path = tmp_path / "v.jsonl"
    rows = [{"case_id": "b", "criterion_id": "x", "checker": "ta", "verdict": "OK"},
            {"case_id": "a", "criterion_id": "x", "checker": "ta", "verdict": "OK"}]  # fmt: skip
    au.merge(path, rows, ("case_id", "criterion_id", "checker"))
    first = path.read_text()
    au.merge(path, rows[:1], ("case_id", "criterion_id", "checker"))
    assert path.read_text() == first and first.index('"a"') < first.index('"b"')


# --- settling and the report ------------------------------------------------------------------


def test_disputed_units_are_settled_by_the_pair(tmp_path):
    ta = au.import_sheet(_filled(tmp_path, "ta"), _plan(), "ta", _silver(), fx.TREE)
    tb = au.import_sheet(_filled(tmp_path, "tb", edit=_wrong), _plan(), "tb", _silver(), fx.TREE)
    verdicts = ta + tb
    cid = _plan()["cases"][0]["case_id"]
    assert au.disagreements(_plan(), verdicts) == [(cid, fx.RED)]
    sheet = au.settle_sheet(_plan(), verdicts, _silver(), fx.TREE)
    [row] = list(csv.DictReader(io.StringIO(sheet)))
    assert row["first"].startswith("ta: OK") and row["second"].startswith("tb: WRONG_STATUS")
    row.update(verdict="OK", note="the screen names this item")
    buf = io.StringIO()
    w = csv.DictWriter(buf, au.SETTLE_COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerow(row)
    [s] = au.import_settled(buf.getvalue(), _plan(), verdicts, _silver(), on=DAY)
    assert (s["verdict"], s["settled_by"]) == ("OK", ["ta", "tb"])
    with pytest.raises(au.AuditError, match="needs a note"):
        au.import_settled(buf.getvalue().replace("the screen names this item", ""), _plan(),
                          verdicts, _silver())  # fmt: skip
    other = buf.getvalue().replace(fx.RED, fx.CONSERVATIVE)
    with pytest.raises(au.AuditError, match="not a disputed unit"):
        au.import_settled(other, _plan(), verdicts, _silver())


def _ruling_sheet(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, au.SETTLE_COLUMNS, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows({c: "" for c in au.SETTLE_COLUMNS} | r for r in rows)
    return buf.getvalue()


def test_a_ruling_overturns_agreed_units_only_with_a_reference_and_a_note(tmp_path):
    ta = au.import_sheet(_filled(tmp_path, "ta", edit=_wrong), _plan(), "ta", _silver(), fx.TREE)
    tb = au.import_sheet(_filled(tmp_path, "tb", edit=_wrong), _plan(), "tb", _silver(), fx.TREE)
    verdicts = ta + tb  # both say WRONG_STATUS on the red flag: agreed, not disputed
    cid = _plan()["cases"][0]["case_id"]
    status = {x.criterion_id: x.status for x in _silver() if x.case_id == cid}[fx.RED]
    row = {"case_id": cid, "criterion_id": fx.RED, "silver_status": status, "verdict": "OK",
           "note": "the ruling: this screen settles it"}  # fmt: skip
    [s] = au.import_settled(_ruling_sheet([row]), _plan(), verdicts, _silver(), on=DAY,
                            ruling="tc's ruling, Nov 1")  # fmt: skip
    assert (s["verdict"], s["ruling"], s["settled_by"]) == ("OK", "tc's ruling, Nov 1",
                                                             ["ta", "tb"])  # fmt: skip
    # without --ruling an agreed unit is still refused, and a ruling needs a note and a reference
    with pytest.raises(au.AuditError, match="not a disputed unit"):
        au.import_settled(_ruling_sheet([row]), _plan(), verdicts, _silver())
    with pytest.raises(au.AuditError, match="needs a note"):
        au.import_settled(_ruling_sheet([row | {"note": ""}]), _plan(), verdicts, _silver(),
                          ruling="tc's ruling")  # fmt: skip
    with pytest.raises(au.AuditError, match="needs a reference"):
        au.import_settled(_ruling_sheet([row]), _plan(), verdicts, _silver(), ruling=" ")
    # a ruling can't settle a disputed unit, nor restate the agreed verdict
    disputed = au.import_sheet(_filled(tmp_path, "tb"), _plan(), "tb", _silver(), fx.TREE)
    with pytest.raises(au.AuditError, match="not an agreed unit"):
        au.import_settled(_ruling_sheet([row]), _plan(), ta + disputed, _silver(), ruling="r")
    [agreed] = [v for v in ta if v["criterion_id"] == fx.RED and v["case_id"] == cid]
    same = row | {"verdict": agreed["verdict"], "correct_status": agreed["correct_status"]}
    with pytest.raises(au.AuditError, match="nothing to overturn"):
        au.import_settled(_ruling_sheet([same]), _plan(), verdicts, _silver(), ruling="r")


def test_the_cli_takes_a_ruling_on_the_reaudit_only(tmp_path):
    sheet = tmp_path / "s.csv"
    sheet.write_text(_ruling_sheet([]))
    with pytest.raises(SystemExit, match="--ruling is for the re-audit"):
        au.main(["import-settled", "--tree", str(REPO_ROOT / "data" / "criteria" /
                 "criteria_tree.v1.json"), "--ruling", "r", str(sheet)])  # fmt: skip


# Silver for every case in the report tests: red flag NOT_MET, the other two MET, which
# approves. Correcting conservative care to NOT_DOCUMENTED makes it a records request.
SILVER = {fx.RED: "NOT_MET", fx.CONSERVATIVE: "MET", fx.RADICULAR: "MET"}


def _big(errors=0, cases=80, disagree=0, status_fixes=0, kind="MISSED_EVIDENCE"):
    """80 cases on the fixture tree, both checkers in. The first `errors` labels get an agreed
    `kind` verdict; the first `status_fixes` cases get an agreed WRONG_STATUS on conservative
    care that changes their outcome; `disagree` more labels are left for the pair to settle."""
    leaves = [lf.id for lf in fx.TREE.leaves()]
    plan = {"scope": "dev silver only", "checkers": list(CHECKERS),
            "cases": [{"case_id": f"c{i:02d}", "partition": "train" if i % 2 else "dev-test",
                       "checkers": ["ta", "tb"]} for i in range(cases)]}  # fmt: skip
    verdicts, k = [], 0
    for i, x in enumerate(plan["cases"]):
        for leaf in leaves:
            v, fix = ("OK", None)
            if i < status_fixes and leaf == fx.CONSERVATIVE:
                v, fix = "WRONG_STATUS", "NOT_DOCUMENTED"
            elif k < errors:
                v = kind
            w = "WRONG_EVIDENCE" if errors <= k < errors + disagree and v == "OK" else v
            k += 1
            verdicts += [{"case_id": x["case_id"], "criterion_id": leaf, "checker": "ta",
                          "verdict": v, "correct_status": fix, "note": ""},
                         {"case_id": x["case_id"], "criterion_id": leaf, "checker": "tb",
                          "verdict": w, "correct_status": fix, "note": ""}]  # fmt: skip
    silver = {x["case_id"]: dict(SILVER) for x in plan["cases"]}
    return plan, verdicts, silver


def _report(plan, verdicts, silver, settled=()):
    return au.report(plan, verdicts, list(settled), fx.TREE, silver, fx.RED_FLAGS)


def test_the_headline_passes_on_the_outcome_change_rate():
    # 0 of 80 outcomes changed bounds it at 4.6%; one changed outcome fails
    plan, verdicts, silver = _big()
    r = _report(plan, verdicts, silver)
    assert r["line"].startswith("PASS") and r["outcome_change_rate"]["n"] == 80
    assert round(r["outcome_change_rate"]["wilson_high"], 3) == 0.046
    plan, verdicts, silver = _big(status_fixes=1)
    r = _report(plan, verdicts, silver)
    assert r["line"].startswith("FAIL") and r["outcome_change_rate"]["errors"] == 1


def test_errors_that_change_no_outcome_dont_fail_the_headline():
    # evidence errors in several cases: every outcome stays, so the headline passes, while the
    # any-error case rate and the per-label rate report them
    plan, verdicts, silver = _big(errors=5, kind="WRONG_EVIDENCE")
    r = _report(plan, verdicts, silver)
    assert r["line"].startswith("PASS") and r["outcome_change_rate"]["errors"] == 0
    assert r["case_error_rate"]["errors"] == 2 and r["label_error_rate"]["errors"] == 5
    assert r["by_error_type"] == {"WRONG_EVIDENCE": 5}
    assert set(r["by_partition"]) == {"train", "dev-test"} and len(r["by_criterion"]) == 3


def test_the_generator_line_is_per_label():
    # 240 labels on the fixture tree: up to 5 wrong pass (800 on tree v1: up to 27)
    plan, verdicts, silver = _big(errors=5)
    assert _report(plan, verdicts, silver)["generator_line"].startswith("OK")
    plan, verdicts, silver = _big(errors=6)
    r = _report(plan, verdicts, silver)
    assert r["generator_line"].startswith("FIX THE GENERATOR")
    assert r["label_error_rate"]["n"] == 240


def test_the_report_waits_for_missing_verdicts_and_unsettled_units():
    plan, verdicts, silver = _big(disagree=3)
    r = _report(plan, verdicts, silver)
    assert r["line"] == "INCOMPLETE: 0 verdicts missing, 3 units to settle"
    assert r["generator_line"] == "INCOMPLETE"
    assert r["checker_agreement"]["units"] == 240 and r["checker_agreement"]["raw"] < 1
    settled = [{"case_id": c, "criterion_id": k, "verdict": "OK", "correct_status": None}
               for c, k in r["pending_settle"]]  # fmt: skip
    assert _report(plan, verdicts, silver, settled)["line"].startswith("PASS")
    r = _report(plan, verdicts[2:], silver, settled)
    assert r["line"].startswith("INCOMPLETE: 1 verdicts missing")
    text = au.summary(_report(plan, verdicts, silver, settled))
    assert "PASS" in text and "outcome changed: 0 of 80" in text and "generator: OK" in text
    # an agreed error in a case that still has a unit to settle: the case rate counts complete
    # cases only, on both sides of the fraction
    plan, verdicts, silver = _big(errors=1, disagree=3)
    r = _report(plan, verdicts, silver)
    assert r["case_error_rate"] == {**r["case_error_rate"], "errors": 0, "n": 78}  # c00, c01 open


def test_a_ruling_replaces_the_agreed_verdict_in_the_report():
    # one agreed WRONG_STATUS that changes an outcome fails the headline; a ruling that it is
    # OK restores the pass, and a settled row without a ruling on an agreed unit is ignored
    plan, verdicts, silver = _big(status_fixes=1)
    assert _report(plan, verdicts, silver)["line"].startswith("FAIL")
    unit = {"case_id": "c00", "criterion_id": fx.CONSERVATIVE, "verdict": "OK",
            "correct_status": None}  # fmt: skip
    assert _report(plan, verdicts, silver, [unit])["line"].startswith("FAIL")
    r = _report(plan, verdicts, silver, [unit | {"ruling": "tc's ruling, Nov 1"}])
    assert r["line"].startswith("PASS") and r["label_error_rate"]["errors"] == 0


def test_the_module_reads_dev_silver_only():
    src = (REPO_ROOT / "policylens" / "labels" / "audit.py").read_text()
    assert not re.search(r"SILVER_HOLDOUT|CASES_HOLDOUT|holdout_path|silver_holdout", src)
    assert au.PARTITIONS == ("train", "validation", "dev-test")


def test_the_report_requires_the_trees_red_flags():
    # no default: an empty list would derive red-flag cases' outcomes wrongly
    import inspect

    assert inspect.signature(au.report).parameters["red_flags"].default is inspect.Parameter.empty
    plan, verdicts, silver = _big()
    with pytest.raises(TypeError):
        au.report(plan, verdicts, [], fx.TREE, silver)


# --- "When it runs": a checker audits only after sealing all their gold labels -----------------


def test_a_checker_exports_only_after_a_complete_seal_matching_the_posted_hash(tmp_path):
    from policylens.labels import batches as bt
    from tests.labels.test_batches import HANDLES as BH
    from tests.labels.test_batches import _sealed
    from tests.labels.test_batches import _world as batch_world

    a, r, c = batch_world()
    bplan = bt.make_plan(bt.gold_order(a, r, c), BH)
    sealed = tmp_path / "sealed"
    sealed.mkdir()
    with pytest.raises(au.AuditError, match="no sealed gold labels"):
        au.check_sealed("ta", "0" * 8, bplan, fx.TREE, sealed)
    part = _sealed(tmp_path / "part", bplan, c, "ta", bplan["shared"])  # shared only
    (sealed / "ta.jsonl").write_text(part)
    with pytest.raises(au.AuditError, match="seal them all"):
        au.check_sealed("ta", bt.sha256(part), bplan, fx.TREE, sealed)
    full = _sealed(tmp_path / "full", bplan, c, "ta")
    (sealed / "ta.jsonl").write_text(full)
    with pytest.raises(au.AuditError, match="doesn't match the posted hash"):
        au.check_sealed("ta", bt.sha256(part), bplan, fx.TREE, sealed)
    with pytest.raises(au.AuditError, match="doesn't match"):
        au.check_sealed("ta", bt.sha256(full)[:7], bplan, fx.TREE, sealed)  # too short
    au.check_sealed("ta", bt.sha256(full)[:8], bplan, fx.TREE, sealed)  # a posted prefix


def test_export_can_write_one_checkers_folder_only(tmp_path):
    counts = au.export(_plan(), _cases(), _silver(), fx.TREE, tmp_path, only=["tb"])
    assert counts == {"tb": 1} and [p.name for p in tmp_path.iterdir()] == ["tb"]
    with pytest.raises(au.AuditError, match="not a checker"):
        au.export(_plan(), _cases(), _silver(), fx.TREE, tmp_path, only=["zz"])


# --- sealing and collecting verdicts: the two checkers of a case stay independent --------------


def _fill_dir(tmp_path, checker, cids=None, verdict="OK"):
    """Export the plan's sheets and fill this checker's (all, or `cids`) with one verdict."""
    au.export(_plan(), _cases(), _silver(), fx.TREE, tmp_path)
    d = tmp_path / checker
    for cid in cids if cids is not None else au.assigned(_plan(), checker):
        p = d / f"{cid}.audit.csv"
        rows = list(csv.DictReader(io.StringIO(p.read_text())))
        for r in rows:
            r["verdict"] = verdict
            r["note"] = "" if verdict == "OK" else "why"
        buf = io.StringIO()
        w = csv.DictWriter(buf, au.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        p.write_text(buf.getvalue())
    return d


def test_seal_imports_started_sheets_only_with_a_stable_hash(tmp_path):
    first = au.assigned(_plan(), "ta")[:1]
    d = _fill_dir(tmp_path, "ta", first)
    rows = au.seal(_plan(), "ta", d, _silver(), fx.TREE, DAY)
    assert {r["case_id"] for r in rows} == set(first) and {r["checker"] for r in rows} == {"ta"}
    assert au.complete(_plan(), "ta", rows, fx.TREE) == 1
    again = au.seal(_plan(), "ta", d, _silver(), fx.TREE, DAY)
    assert au.sha256(au.sealed_text(again)) == au.sha256(au.sealed_text(rows))


def test_seal_refuses_a_bad_sheet_naming_it_and_an_unknown_checker(tmp_path):
    d = _fill_dir(tmp_path, "ta", verdict="MAYBE")
    with pytest.raises(au.AuditError, match=r"\.audit\.csv: line 2"):
        au.seal(_plan(), "ta", d, _silver(), fx.TREE, DAY)
    with pytest.raises(au.AuditError, match="not a checker"):
        au.seal(_plan(), "zz", d, _silver(), fx.TREE, DAY)


def test_collect_needs_all_three_complete_with_their_posted_hashes(tmp_path):
    texts = {}
    for h in CHECKERS:
        d = _fill_dir(tmp_path / h, h)
        texts[f"{h}.jsonl"] = au.sealed_text(au.seal(_plan(), h, d, _silver(), fx.TREE, DAY))
    expect = {h: au.sha256(texts[f"{h}.jsonl"]) for h in CHECKERS}
    rows = au.collect(_plan(), texts, fx.TREE, expect)
    assert len(rows) == sum(len(au.assigned(_plan(), h)) for h in CHECKERS) * 3
    with pytest.raises(au.AuditError, match="isn't the one tb posted"):
        au.collect(_plan(), texts, fx.TREE, {**expect, "tb": "0" * 64})
    with pytest.raises(au.AuditError, match=r"no sealed verdicts from \['tc'\]"):
        au.collect(_plan(), {k: v for k, v in texts.items() if k != "tc.jsonl"}, fx.TREE, expect)
    d = _fill_dir(tmp_path / "short", "ta", au.assigned(_plan(), "ta")[:1])
    short = au.sealed_text(au.seal(_plan(), "ta", d, _silver(), fx.TREE, DAY))
    with pytest.raises(au.AuditError, match="ta has finished 1 of 2"):
        au.collect(
            _plan(), {**texts, "ta.jsonl": short}, fx.TREE, {**expect, "ta": au.sha256(short)}
        )
    with pytest.raises(au.AuditError, match="not one checker"):
        au.collect(_plan(), {**texts, "ta.jsonl": texts["ta.jsonl"] + texts["tb.jsonl"]},
                   fx.TREE, expect)  # fmt: skip


def test_there_is_no_unsealed_import_command():
    with pytest.raises(SystemExit):
        au.main(["import", "--tree", "t.json", "--checker", "ta", "x.csv"])


# --- the re-audit after a silver update -------------------------------------------------------


def _updated(change):
    """The fixture silver with `change` applied to one (case, leaf): the silver update."""
    cid = _plan()["cases"][0]["case_id"]
    return [x.model_copy(update=change) if (x.case_id, x.criterion_id) == (cid, fx.RED) else x
            for x in _silver()]  # fmt: skip


def test_the_reaudit_covers_every_changed_label_plus_the_named_leaves():
    after = _updated({"status": "NEEDS_JUDGMENT"})
    plan = au.make_reaudit(_plan(), _silver(), after, always=(fx.CONSERVATIVE,),
                           before_rev="abc", after_rev="def")  # fmt: skip
    first, second = (x["case_id"] for x in _plan()["cases"])
    leaves = {x["case_id"]: x["leaves"] for x in plan["cases"]}
    assert leaves[first] == sorted([fx.RED, fx.CONSERVATIVE]) and leaves[second] == [
        fx.CONSERVATIVE
    ]
    assert [x["checkers"] for x in plan["cases"]] == [x["checkers"] for x in _plan()["cases"]]
    assert plan["round"] == "reaudit" and plan["silver_before"] == "abc"
    ev = _updated({"evidence": []})  # an evidence change alone counts too
    assert fx.RED in {x["case_id"]: x["leaves"] for x in au.make_reaudit(
        _plan(), _silver(), ev, always=())["cases"]}[first]  # fmt: skip


def test_reaudit_sheets_hold_their_leaves_and_import_needs_exactly_those(tmp_path):
    after = _updated({"status": "NEEDS_JUDGMENT"})
    plan = au.make_reaudit(_plan(), _silver(), after, always=(fx.CONSERVATIVE,))
    au.export(plan, _cases(), after, fx.TREE, tmp_path, only=["ta"])
    first = plan["cases"][0]["case_id"]
    rows = list(csv.DictReader(io.StringIO((tmp_path / "ta" / f"{first}.audit.csv").read_text())))
    assert [r["criterion_id"] for r in rows] == au.case_leaves(plan, fx.TREE, first)
    text = ""
    for cid in au.assigned(plan, "ta"):
        rs = list(csv.DictReader(io.StringIO((tmp_path / "ta" / f"{cid}.audit.csv").read_text())))
        for r in rs:
            r["verdict"] = "OK"
        buf = io.StringIO()
        w = csv.DictWriter(buf, au.COLUMNS, lineterminator="\n")
        if not text:
            w.writeheader()
        w.writerows(rs)
        text += buf.getvalue()
    got = au.import_sheet(text, plan, "ta", after, fx.TREE, on=DAY)
    assert len(got) == 3 and au.complete(plan, "ta", got, fx.TREE) == 2
    full = _filled(tmp_path / "full", "ta")  # a round-1 sheet: every leaf
    with pytest.raises(au.AuditError, match="not audited in this round"):
        au.import_sheet(full.replace("NEEDS_JUDGMENT", "x"), plan, "ta", after, fx.TREE)
    assert au.round_paths(plan)["verdicts"].name == "silver_reaudit.jsonl"
    assert au.round_paths(_plan())["verdicts"] == au.VERDICTS  # round 1 keeps its paths


def test_the_reaudits_verdicts_replace_round_1s_on_its_units_only():
    after = _updated({"status": "NEEDS_JUDGMENT"})
    plan = au.make_reaudit(_plan(), _silver(), after, always=())
    first = plan["cases"][0]["case_id"]
    base = [{"case_id": x["case_id"], "criterion_id": lf.id, "checker": h, "verdict": "OK"}
            for x in _plan()["cases"] for lf in fx.TREE.leaves()
            for h in x["checkers"]]  # fmt: skip
    new = [{"case_id": first, "criterion_id": fx.RED, "checker": h, "verdict": "WRONG_STATUS"}
           for h in ("ta", "tb")]  # fmt: skip
    rows = au.combine(base, new, plan, fx.TREE)
    assert len(rows) == len(base)
    assert {r["verdict"] for r in rows if (r["case_id"], r["criterion_id"]) == (first, fx.RED)} == {
        "WRONG_STATUS"}  # fmt: skip
    assert {r["verdict"] for r in rows if r["criterion_id"] != fx.RED} == {"OK"}
