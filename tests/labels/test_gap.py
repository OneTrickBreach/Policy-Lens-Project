"""The silver-gold gap (B10.2) on the pipeline fixture only: hand-written cases, never real case
text. Silver labels start as a copy of the fixture's gold, so each test's change is the gap."""

import json
from datetime import date

import pytest

from policylens import decide
from policylens.labels import gap
from policylens.schemas import GoldLabel, LabeledSpan
from policylens.schemas.manifest import ManifestCriterion, PlantedSpan
from tests.fixtures import pipeline as fx
from tests.labels.test_silver import DAY, _map, _records, _view

CONS, RAD, RED = fx.CONSERVATIVE, fx.RADICULAR, fx.RED


def _silver(change=None):
    """Silver labels equal to the fixture's gold, with `change`: {(case, leaf): (status,
    evidence)}, evidence None to keep gold's spans."""
    out = []
    for x in fx.gold():
        status, evidence = (change or {}).get((x.case_id, x.criterion_id), (x.status, None))
        out.append(x.model_copy(update={"annotator": "silver:notes-v6", "status": status,
                                        "evidence": x.evidence if evidence is None
                                        else evidence}))  # fmt: skip
    return out


def _compare(silver, gold=None, **kw):
    return gap.compare(gold or fx.gold(), silver, fx.TREE, fx.cases(), red_flags=fx.RED_FLAGS,
                       **kw)  # fmt: skip


def _span_of(case, leaf, support):
    g = next(x for x in fx.gold() if (x.case_id, x.criterion_id) == (case, leaf))
    return [LabeledSpan(span=e.span, stance=e.stance, support=support) for e in g.evidence]


def test_silver_equal_to_gold_has_no_gap():
    r = _compare(_silver())
    assert r["cases"] == 7 and r["units"] == 21
    assert r["status"]["overall"]["agreement"]["point"] == 1.0
    assert r["status_disagreements"] == [] and r["outcome"]["disagreements"] == []
    assert r["outcome"]["agreement"]["successes"] == 7
    ev = r["evidence"]
    assert ev["gold_cited_by_silver"]["overall"]["point"] == 1.0
    assert ev["silver_confirmed_by_gold"]["overall"]["point"] == 1.0
    assert ev["support"]["overall"]["table"] == {"ENTAILED": {"ENTAILED": 18}}


def test_not_met_against_not_documented_is_its_own_count_never_agreement():
    r = _compare(_silver({("fx-02-near-miss", CONS): ("NOT_DOCUMENTED", [])}))
    leaf = r["status"][CONS]
    assert leaf["not_met_vs_not_documented"] == 1
    assert leaf["table"]["NOT_MET"] == {"NOT_DOCUMENTED": 1}
    assert r["status_disagreements"] == [["fx-02-near-miss", CONS, "NOT_MET", "NOT_DOCUMENTED"]]
    # gold's refuting span is now uncited by silver
    assert r["evidence"]["gold_cited_by_silver"][CONS]["successes"] == 5
    assert r["evidence"]["gold_cited_by_silver"][CONS]["n"] == 6


def test_a_case_silver_approves_and_gold_does_not_is_counted():
    support = _span_of("fx-02-near-miss", CONS, "ENTAILED")
    support = [e.model_copy(update={"stance": "SUPPORTS"}) for e in support]
    r = _compare(_silver({("fx-02-near-miss", CONS): ("MET", support)}))
    out = r["outcome"]
    gold_outcome = decide.status_outcome(
        fx.TREE, {RED: "NOT_MET", CONS: "NOT_MET", RAD: "MET"}, red_flags=fx.RED_FLAGS
    )[0]
    assert out["disagreements"] == [["fx-02-near-miss", gold_outcome, "AUTO_APPROVE"]]
    approves = out["silver_approves_gold_doesnt"]
    assert approves["successes"] == 1 and approves["n"] == 5
    assert out["gold_approves_silver_doesnt"]["successes"] == 0
    # the span is cited with the other stance: not confirmed, and no support pair
    assert r["evidence"]["silver_confirmed_by_gold"][CONS]["successes"] == 5


def test_a_near_miss_silver_calls_proof_shows_in_the_support_table():
    r = _compare(
        _silver({("fx-01-clean", CONS): ("MET", _span_of("fx-01-clean", CONS, "NOT_ENTAILED"))})
    )
    assert r["status"][CONS]["agreement"]["point"] == 1.0  # same status, different support
    sup = r["evidence"]["support"][CONS]
    assert sup["table"]["ENTAILED"] == {"ENTAILED": 5, "NOT_ENTAILED": 1}
    assert r["evidence"]["silver_confirmed_by_gold"][CONS]["n"] == 5  # NOT_ENTAILED isn't cited
    assert r["evidence"]["gold_cited_by_silver"][CONS]["successes"] == 5


def test_kappa_per_leaf_matches_agreement_module():
    r = _compare(_silver({("fx-05-silent", RAD): ("MET", [])}))
    rad = r["status"][RAD]
    assert rad["n"] == 7 and rad["agreement"]["successes"] == 6
    # gold: 5 MET 2 ND; silver: 6 MET 1 ND. p_o = 6/7, p_e = (5*6 + 2*1)/49
    p_o, p_e = 6 / 7, 32 / 49
    assert rad["kappa"] == pytest.approx((p_o - p_e) / (1 - p_e))


def test_unblinded_gold_is_reported_with_and_without():
    gold = [x.model_copy(update={"annotator": "tc"}) if x.case_id == "fx-01-clean" else x
            for x in fx.gold()]  # fmt: skip
    r = _compare(_silver(), gold=gold, unblinded=["tc"])
    assert r["labels_from_unblinded"] == 3
    assert r["status"]["overall"]["n"] == 21 and r["status_blind"]["overall"]["n"] == 18
    assert "status_blind" not in _compare(_silver())


def _criterion(status, *planted):
    g = fx.gold()[0].evidence[0].span
    spans = [PlantedSpan(span=g, role=role, injection=inj, template_id=t)
             for role, inj, t in planted]  # fmt: skip
    return ManifestCriterion(criterion_id=CONS, intended_status=status, planted=spans)


def test_kinds_name_what_was_planted():
    assert gap.kinds(_criterion("MET", ("SUPPORTING", "NONE", None))) == ["PLAIN"]
    assert gap.kinds(_criterion("NOT_DOCUMENTED")) == ["NOT_DOCUMENTED"]
    cmp = _criterion("MET", ("SUPPORTING", "NEGATION", "CMP-03"))
    assert gap.kinds(cmp) == ["COMPOUND_NEGATION", "NEGATION"]
    vague = _criterion("MET", ("NEAR_MISS", "VAGUE_DURATION", "VD-01"), ("SUPPORTING", "NONE",
                                                                         None))  # fmt: skip
    assert gap.kinds(vague) == ["VAGUE_DURATION"]


def test_status_by_kind_comes_from_the_manifests():
    cases = [c.model_copy(update={"pool": "silver"}) for c in fx.cases()]
    from policylens.labels import silver

    manifests, _ = silver.build(_records(cases), cases, fx.TREE, _map())
    r = _compare(_silver({("fx-07-contradiction", CONS): ("MET", None)}), manifests=manifests)
    kinds = r["status_by_kind"]
    assert kinds["CONTRADICTION"]["n"] == 1 and kinds["CONTRADICTION"]["agreement"]["point"] == 0
    assert kinds["NOT_DOCUMENTED"]["n"] == 4
    assert kinds["overall"]["n"] == 21
    assert r["cases_with_a_hard_injection"] == 3  # the contradiction, and two silent cases


def test_silver_for_labels_gold_pool_cases_without_changing_them():
    cases = fx.cases()  # gold pool, which silver.build gives no labels
    manifests, labels = gap.silver_for(_records(cases), cases, fx.TREE, _map())
    assert _view(labels) == _view(fx.gold())
    assert len(manifests) == 7
    assert {x.annotator for x in labels} == {"silver:notes-v6"}
    assert {c.pool for c in cases} == {"gold"}
    assert {x.labeled_on for x in labels} == {DAY}


@pytest.mark.parametrize(
    ("silver", "match"),
    [
        (lambda s: s[1:], "have no silver label"),
        (lambda s: [*s, s[0]], "two silver labels"),
        (lambda s: [s[0].model_copy(update={"annotator": "deva"}), *s[1:]], "isn't a silver"),
    ],
)
def test_missing_doubled_or_human_silver_labels_are_refused(silver, match):
    with pytest.raises(ValueError, match=match):
        _compare(silver(_silver()))


def test_silver_labels_of_cases_gold_lacks_are_left_out():
    extra = GoldLabel(case_id="fx-99-unlabeled", criterion_id=CONS, status="MET", evidence=[],
                      annotator="silver:notes-v6", labeled_on=date(2026, 11, 1))  # fmt: skip
    assert _compare([*_silver(), extra])["cases"] == 7


def test_the_report_holds_no_case_text():
    r = json.dumps(_compare(_silver({("fx-02-near-miss", CONS): ("NOT_DOCUMENTED", [])})))
    for notes, _ in fx.CASES.values():
        for note in notes:
            for sentence in note.split(". "):
                assert len(sentence) < 12 or sentence not in r


# --- the command: when each part may run (Track C, Nov 15) ----------------------------------

PLAN = {"round": "2b", "annotators": ["ta", "tb"], "shared": ["fx-01-clean"],
        "single": {"ta": ["fx-02-near-miss"], "tb": ["fx-03-negated-red-flag"]}}  # fmt: skip


def _batch(h, cases=None):
    """A complete round-2b batch for `h`: every leaf of its shared and single cases."""
    mine = cases or [*PLAN["shared"], *PLAN["single"][h]]
    return [x.model_copy(update={"annotator": h}) for x in fx.gold() if x.case_id in mine]


def _write(path, labels):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(x.model_dump_json() + "\n" for x in labels))


def _seals(tmp_path, part, annotator="ta"):
    gap.require_seals(part, PLAN, fx.TREE, annotator, sealed_dir=tmp_path / "sealed",
                      labels_dir=tmp_path / "labels", gold=tmp_path / "dev.jsonl")  # fmt: skip


def test_validation_waits_for_your_own_complete_seal(tmp_path):
    with pytest.raises(gap.GapError, match="after your round-2b seal: ta hasn't sealed"):
        _seals(tmp_path, "validation")
    _write(tmp_path / "sealed" / "ta.jsonl", _batch("ta", ["fx-01-clean"]))
    with pytest.raises(gap.GapError, match="incomplete"):
        _seals(tmp_path, "validation")
    _write(tmp_path / "sealed" / "ta.jsonl", _batch("ta"))
    _seals(tmp_path, "validation")  # tb's seal isn't needed for validation
    with pytest.raises(gap.GapError, match="isn't a round-2b annotator"):
        _seals(tmp_path, "validation", "tc")


@pytest.mark.parametrize("part", ["dev-test", "adversarial"])
def test_dev_test_and_copies_wait_for_all_three_seals_collected(tmp_path, part):
    _write(tmp_path / "sealed" / "ta.jsonl", _batch("ta"))  # your own seal isn't enough
    _write(tmp_path / "labels" / "ta.jsonl", _batch("ta"))
    with pytest.raises(gap.GapError, match="all three round-2b seals: tb hasn't sealed"):
        _seals(tmp_path, part)
    _write(tmp_path / "labels" / "tb.jsonl", _batch("tb"))
    _write(tmp_path / "dev.jsonl", _batch("ta"))
    with pytest.raises(gap.GapError, match="tb's round-2b labels aren't collected"):
        _seals(tmp_path, part)
    _write(tmp_path / "dev.jsonl", _batch("ta") + _batch("tb"))
    _seals(tmp_path, part)


def test_run_compares_the_pools_labeled_cases():
    cases = fx.cases()
    gold = [x for x in fx.gold() if x.case_id != "fx-05-silent"]  # one case gold lacks
    sil, r = gap.run("validation", cases, _records(cases), gold, fx.TREE, _map(), {},
                     fx.RED_FLAGS)  # fmt: skip
    assert (r["part"], r["pool"], r["cases"]) == ("validation", "gold", 6)
    assert len(sil) == 18 and r["status"]["overall"]["agreement"]["point"] == 1.0
    assert "status_by_kind" in r
    # the adversarial part compares only adversarial-pool cases
    _, adv = gap.run("adversarial", [c.model_copy(update={"pool": "adversarial"}) for c in cases],
                     _records(cases), gold, fx.TREE, _map(), {}, fx.RED_FLAGS)  # fmt: skip
    assert adv["cases"] == 6


def test_the_command_refuses_before_the_seals_and_writes_nothing(tmp_path, monkeypatch, capsys):
    plan, tree = tmp_path / "plan.json", tmp_path / "tree.json"
    plan.write_text(json.dumps(PLAN))
    tree.write_text(fx.TREE.model_dump_json())
    monkeypatch.setattr(gap.batches, "SEALED_DIR", tmp_path / "sealed")
    monkeypatch.setattr(gap.batches, "LABELS_DIR", tmp_path / "labels")
    out = tmp_path / "gap"
    args = ["--annotator", "ta", "--tree", str(tree), "--concept-map", "x", "--red-flags", "x"]
    for part in ("validation", "dev-test", "adversarial"):
        with pytest.raises(SystemExit, match="refused: .*round-2b seal"):
            gap.main(["--part", part, *args], plan_path=plan, out_dir=out)
    assert not out.exists()


def test_the_parts_are_dev_only_and_write_to_data_gap():
    assert {p for p, _, _ in gap.PARTS.values()} == {"validation", "dev-test", "adversarial"}
    assert gap.GAP_DIR == gap.config.DATA_DIR / "gap"
    assert gap.config.SILVER_DEV.parent != gap.GAP_DIR


@pytest.mark.parametrize("flag", ["--tree", "--concept-map", "--red-flags"])
def test_every_input_path_is_checked_for_the_holdout_before_anything_opens(tmp_path, flag):
    args = {"--tree": "t.json", "--concept-map": "m.json", "--red-flags": "r.json"}
    args[flag] = str(tmp_path / "holdout" / "x.json")  # never created: refused before opening
    argv = ["--part", "validation", "--annotator", "ta"]
    argv += [x for k, v in args.items() for x in (k, v)]
    with pytest.raises(PermissionError, match="D-008"):
        gap.main(argv, plan_path=tmp_path / "plan.json", out_dir=tmp_path / "gap")


def test_the_adversarial_part_leaves_out_the_copies_the_scored_pool_drops():
    cases, gold = fx.cases(), fx.gold()
    copies = [c.model_copy(update={"pool": "adversarial"}) for c in cases]
    drop = {cases[0].case_id}
    _, adv = gap.run("adversarial", copies, _records(cases), gold, fx.TREE, _map(), {},
                     fx.RED_FLAGS, fallback=DAY, leave_out=drop)  # fmt: skip
    assert adv["left_out"] == [cases[0].case_id]
    assert adv["cases"] == len(cases) - 1
    _, full = gap.run("adversarial", copies, _records(cases), gold, fx.TREE, _map(), {},
                      fx.RED_FLAGS, fallback=DAY)  # fmt: skip
    assert "left_out" not in full and full["cases"] == len(cases)
