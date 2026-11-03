"""Regression tests for the Phase 1 independent review (Oct 30): one test per finding, each
failing on the code the review read. Findings are numbered as the review numbered them;
blocker 1 (episode care by date) is in test_cohort_facts.py."""

import builtins
import json
import re
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from policylens import config
from policylens.data import pt_missing as ptm
from policylens.data import splits
from policylens.data.notes import generate as g
from policylens.data.notes import injections as inj
from policylens.data.notes import templates as tpl
from policylens.data.synthea import build_modules as m
from policylens.data.synthea import cohort, run
from policylens.fhir import render
from policylens.labels import sheets
from tests.data.test_notes import FakeClient, _answer, _assignment, _case, _plan
from tests.fixtures import pipeline as fx
from tests.fixtures.synthea_bundle import ONSET, bundle, condition, med

COHORT = config.DATA_DIR / "synthea" / "output"
needs_cohort = pytest.mark.skipif(
    not (COHORT / "facts.jsonl").exists() or not splits.ASSIGNMENT.exists(),
    reason="no generated cohort",
)


def _rf_silent_plan(res, f, partition="validation", hard=None):
    """A plan whose red flags are left unmentioned (the screen is drawn per case ID)."""
    for i in range(400):
        a = _assignment(case_id=f"lbp-{i:010x}", partition=partition)
        plan = _plan(a, res, f, hard)
        if plan.status["RF"] == "NOT_DOCUMENTED":
            return a, plan
    raise AssertionError("no case ID gave a silent red-flag plan")


def _partition_plan(partition):
    rows = {json.loads(x)["patient_id"]: json.loads(x)
            for x in (COHORT / "facts.jsonl").read_text("utf-8").splitlines()}  # fmt: skip
    xs = sorted(
        (x for x in splits.load() if x.partition == partition and x.pool != "spare"),
        key=lambda x: x.order,
    )  # the slots that ship, as generate_partition plans them
    cases = []
    for x in xs:
        res = cohort.load(COHORT / rows[x.patient_id]["bundle"])
        cases.append((replace(x, branch=rows[x.patient_id]["branch"]),
                      tpl.record(cohort.facts(res), res)))  # fmt: skip
    return cases, inj.plan_partition(cases, g.SEED)


# --- blockers --------------------------------------------------------------------------------


def test_2_silent_red_flags_get_no_neurological_exam():
    res, f = _case()
    a, plan = _rf_silent_plan(res, f)
    exam = next(i for i in plan.items if i.concept == "EXAM")
    assert "mention no strength" in exam.instruction
    leak = _answer(plan, f, extra_text=" Strength and reflexes are normal.")
    with pytest.raises(g.GenerationError, match="RF planned silent"):
        g.realize(plan, tpl.record(f, res), [], leak, a.case_id)


def test_3_short_pt_with_an_nsaid_plants_the_nsaids_short_course():
    res, f = _case(visits=4)  # 4 visits: under 4 weeks; naproxen started with PT
    plan = _plan(_assignment(), res, f)
    assert plan.status["CONS"] == "NOT_MET"
    nsaid = [i for i in plan.items if i.concept == "CONS" and i.note == "visit"]
    assert nsaid and "naproxen" in nsaid[0].instruction and nsaid[0].role == "REFUTING"


def test_3_timing_templates_refuse_a_long_nsaid_course():
    res, f = _case(visits=1)
    f = replace(f, order_during_care=True, requested_on=f.pt_course.visits[0] + timedelta(3))
    short = tpl.Record(f, f.requested_on - timedelta(10), ())
    long = tpl.Record(f, f.requested_on - timedelta(30), ())
    for t in ("NM-CONS-01", "NM-CONS-10"):
        assert tpl.BY_ID[t].requires(short) and not tpl.BY_ID[t].requires(long)


def test_4_contradiction_must_claim_four_weeks_or_more():
    res, f = _case(visits=4)
    plan = _plan(_assignment(), res, f, {"hard": ["CONTRADICTION"], "near_miss": []})
    claim = next(i for i in plan.items if i.injection == "CONTRADICTION" and i.note == "visit")
    assert claim.min_weeks == 4 and re.search(r"\b([6-9]|10) weeks\b", claim.instruction)
    obj = json.loads(_answer(plan, f))
    for s in obj["spans"]:
        if s["id"] == claim.id:
            vague = "She finished her full course of physical therapy."
            for n in obj["notes"]:
                n["text"] = n["text"].replace(s["quote"], vague)
            s["quote"] = vague
    with pytest.raises(g.GenerationError, match="states 0 weeks"):
        g.realize(plan, tpl.record(f, res), [], json.dumps(obj), "lbp-0000000001")


@needs_cohort
def test_5_17_near_misses_are_balanced_and_one_per_concept():
    for partition in ("train", "validation", "dev-test"):
        _, hard = _partition_plan(partition)
        spans = [t for h in hard.values() for t in h["near_miss"]]
        top, count = Counter(spans).most_common(1)[0]
        assert count / len(spans) <= 0.35, (partition, top, count, len(spans))
        for h in hard.values():
            concepts = [tpl.BY_ID[t].concept for t in h["near_miss"]]
            assert len(concepts) == len(set(concepts)), h


@needs_cohort
def test_6_18_dev_test_meets_both_slice_minimums_in_both_directions():
    cases, hard = _partition_plan("dev-test")
    gold = [a for a, _ in cases if a.pool == "gold"]
    f2 = sum(
        sum(1 for t in hard[a.case_id]["near_miss"] if not t.startswith("NM-ORD"))
        + ("VAGUE" in hard[a.case_id]["hard"])
        for a in gold
    )  # near-miss + vague spans
    assert f2 >= inj.MIN_GOLD_NEAR_MISS_SPANS["dev-test"]
    compound = [(a, r) for a, r in cases if a.pool != "spare" and "COMPOUND" in
                hard[a.case_id]["hard"]]  # fmt: skip
    assert len(compound) >= inj.MIN_COMPOUND_CASES["dev-test"]
    supporting = sum(1 for _, r in compound if r.facts.red_flags)
    assert supporting / len(compound) >= 0.35, (supporting, len(compound))


@pytest.mark.parametrize("text", [
    " History of knee injury in 2023, resolved following physiotherapy.",
    " She had a steroid injection in her hip in 2023.",
    " Takes acetaminophen only when the pain flares.",
    " A benign skin lesion was excised in 2023.",
])  # fmt: skip
def test_7_background_facts_in_a_template_families_shape_are_rejected(text):
    res, f = _case()
    plan = _plan(_assignment(), res, f)
    with pytest.raises(g.GenerationError, match="background fact"):
        g.realize(plan, tpl.record(f, res), [], _answer(plan, f, extra_text=text), "lbp-0000000001")


@pytest.mark.parametrize("text", [
    " Knee injury (2023).",  # a bare history item
    "\nNocturia (2023)\n",  # record-true, bare
    " Medications: acetaminophen 325 mg as needed.",  # a recorded PRN order, plainly listed
    " Follow up as needed.",
    " Leaves are starting to fall.",
    " Core strengthening exercises reviewed.",
])  # fmt: skip
def test_7_c_plain_record_facts_and_ordinary_words_are_fine(text):
    """Review C: the checks must not reject what the record states plainly, or ordinary words
    ("as needed", the season, strengthening)."""
    res, f = _case()
    plan = _plan(_assignment(), res, f)
    g.realize(plan, tpl.record(f, res), [], _answer(plan, f, extra_text=text), "lbp-0000000001")


def test_8_the_assignment_record_never_holds_the_branch(tmp_path):
    a = splits.assign([(f"p{i:04d}", "red_flag" if i < 122 else "uncomplicated")
                       for i in range(600)])  # fmt: skip
    text = splits.write(a, "0" * 64, tmp_path / "a.json").read_text("utf-8")
    assert '"branch"' not in text and "red_flag" not in text
    if splits.ASSIGNMENT.exists():
        committed = splits.ASSIGNMENT.read_text("utf-8")
        assert '"branch"' not in committed and "red_flag" not in committed


# --- should-fix ------------------------------------------------------------------------------


def test_9_red_flag_tx_silence_is_recorded_as_style():
    res, f = _case(extra=[condition("hx", m.CANCER_HISTORY, date(2024, 1, 1))])
    plan = _plan(_assignment(), res, f)
    assert plan.status["TX"] == "NOT_DOCUMENTED" and plan.style_silent == ["TX"]


def test_10_a_rejected_slot_is_filled_by_a_spare():
    res, f = _case()
    slot = _assignment(case_id="lbp-00000000a1", pool="gold", order=0)
    spare = _assignment(case_id="lbp-00000000b2", pool="spare", order=40)
    bad = "not json"
    rec = tpl.record(f, res)
    slot_plan = inj.plan_partition([(slot, rec)], g.SEED)[slot.case_id]  # slots only (review A)
    inherited = inj.inherit_plan(slot_plan, replace(spare, pool="gold"), rec)
    assert inherited["hard"] == slot_plan["hard"]  # same record: the spare takes it all
    good = _answer(_plan(replace(spare, pool="gold"), res, f, inherited), f)
    client = FakeClient([bad] * g.MAX_ATTEMPTS + [good])
    done, records = g.generate_partition([(slot, res, f)], [(spare, res, f)], 1, client=client,
                                         log=lambda *_: None)  # fmt: skip
    assert [c.case_id for c in done] == ["lbp-00000000b2"] and done[0].pool == "gold"
    assert records[0]["replaces"] == "lbp-00000000a1"


def test_11_no_care_negation_carries_a_neg_template_of_its_partition():
    res, f = _case(visits=0)
    for partition in ("train", "validation", "dev-test", "holdout"):
        plan = _plan(_assignment(partition=partition), res, f)
        neg = next(i for i in plan.items if i.concept == "CONS" and i.injection == "NEGATION")
        assert neg.template_id and neg.template_id.startswith("NEG-")
        assert tpl.BY_ID[neg.template_id].partition == partition


def test_12_template_states_checked_in_full():
    res, f = _case(visits=11)
    bph = tpl.Record(replace(f, background={**f.background, "bph_nocturia": True}), None, (),
                     bph_onset=f.onset - timedelta(100))  # fmt: skip
    assert not tpl.BY_ID["NM-RF-05"].requires(bph)  # BPH under a year before the episode
    assert tpl.BY_ID["NM-RF-05"].requires(replace(bph, bph_onset=f.onset - timedelta(400)))
    course = cohort.PTCourse("Low back pain", [date(2026, 5, 25), date(2026, 6, 15)])
    spring_start = tpl.Record(replace(f, pt_course=course), None, ())
    assert tpl.BY_ID["VD-03"].requires(spring_start)  # starts in May, runs into summer


@needs_cohort
def test_12_every_conditional_template_both_accepts_and_refuses_someone():
    rows = [json.loads(x) for x in (COHORT / "facts.jsonl").read_text("utf-8").splitlines()]
    recs = []
    for row in rows:
        res = cohort.load(COHORT / row["bundle"])
        recs.append(tpl.record(cohort.facts(res), res))
    for t in tpl.CATALOG:
        if t.requires in (tpl._negated_fact_absent, tpl._document_only) or t.concept == "ORD":
            continue  # unconditional by design (cue patterns; facts the record never models)
        hits = sum(t.requires(r) for r in recs)
        assert 0 < hits < len(recs), (t.id, hits)


def test_13_unplanted_text_arguing_the_other_way_is_rejected():
    res, f = _case(visits=4)  # CONS NOT_MET
    plan = _plan(_assignment(), res, f)
    text = " Sciatica, refractory to conservative management."
    with pytest.raises(g.GenerationError, match="argues against"):
        g.realize(plan, tpl.record(f, res), [], _answer(plan, f, extra_text=text), "lbp-1")


def test_14_rendered_red_flag_lines_are_planted():
    res, f = _case(extra=[condition("hx", m.CANCER_HISTORY, date(2024, 1, 1))])
    a = _assignment()
    gc = g.generate_case(a, res, f, {"hard": [], "near_miss": []},
                         client=FakeClient([_answer(_plan(a, res, f), f)]))  # fmt: skip
    rf = [p for p in gc.record["planted"] if p["concept"] == "RF" and p["quote"].startswith(
        "Condition: H/O: malignant neoplasm")]  # fmt: skip
    assert rf and rf[0]["role"] == "SUPPORTING"


def test_15_no_tree_or_policy_text_reaches_the_generator(tmp_path, monkeypatch):
    """The sentinel sits in the tree, its claims and the policy, where a loader would find
    them; the generator must neither open those folders nor carry the sentinel."""
    sentinel = "ZZ-SENTINEL-CLAIM-TEXT"
    crit, pol = tmp_path / "criteria", tmp_path / "policies"
    crit.mkdir(), pol.mkdir()
    tree = fx.TREE.model_dump(mode="json")
    tree["root"]["children"][0]["claim"] = sentinel
    (crit / "criteria_tree.v0.json").write_text(json.dumps(tree), encoding="utf-8")
    (pol / "policy.txt").write_text(sentinel, encoding="utf-8")
    monkeypatch.setattr(config, "CRITERIA_DIR", crit)
    monkeypatch.setattr(config, "POLICIES_DIR", pol)
    opened = []
    real_open = builtins.open
    monkeypatch.setattr(
        builtins, "open", lambda f, *a, **k: (opened.append(str(f)), real_open(f, *a, **k))[1]
    )
    res, f = _case()
    a = _assignment()
    client = FakeClient([_answer(_plan(a, res, f), f)])
    g.generate_case(a, res, f, {"hard": [], "near_miss": []}, client=client)
    assert sentinel not in json.dumps(client.prompts)
    assert not [p for p in opened if str(crit) in p or str(pol) in p]


def test_16_pt_missing_lexicon_and_decimals():
    for phrase in ("Sciatica, refractory to conservative management.", "Plan to use PRN "
                   "analgesics.", "Continue HEP daily."):  # fmt: skip
        assert ptm.mentions_care(phrase), phrase
    text = "Medications: Meloxicam 7.5 mg BID started today. Sleeps well."
    assert ptm.drop_care_sentences(text) == "Sleeps well."


def test_18_sheets_from_real_cases_carry_no_planting_detail(tmp_path):
    path = config.CASES_DEV_DIR / "validation.jsonl"
    if not path.exists():
        pytest.skip("no committed cases")
    cases = [c for c in g.case_io.read_cases(path)][:5]
    blob = "\n".join(p.read_text("utf-8") for p in sheets.export(cases, fx.TREE, tmp_path))
    assert not re.search(r"\b(NM|VD|CMP|NEG)-[A-Z]*-?\d{2}\b|notes-v\d|prompt_version", blob)


# --- nits ------------------------------------------------------------------------------------


def test_19_dosage_is_read_not_assumed():
    three = med("m3", m.NSAIDS[0], ONSET, "ep")
    three["dosageInstruction"][0]["timing"]["repeat"]["frequency"] = 3
    text = "\n".join(d.text for d in render.render_case(bundle(extra=[three]), "c1",
                                                         ONSET + timedelta(60)))  # fmt: skip
    assert "Dosage: three times daily." in text
    odd = med("m4", m.NSAIDS[0], ONSET, "ep")
    odd["dosageInstruction"] = [{"asNeededBoolean": False}]
    with pytest.raises(ValueError, match="dosage"):
        render.render_case(bundle(extra=[odd]), "c1", ONSET + timedelta(60))


def test_20_a_repeated_quote_is_placed_at_its_last_occurrence():
    res, f = _case()
    plan = _plan(_assignment(), res, f)
    obj = json.loads(_answer(plan, f))
    target = obj["spans"][0]
    visit = next(n for n in obj["notes"] if n["type"] == target["note"])
    visit["text"] = target["quote"] + " " + visit["text"]  # now it occurs twice
    notes, planted = g.realize(plan, tpl.record(f, res), [], json.dumps(obj), "lbp-1")
    doc = next(d for d in notes if d.document_id == planted[0].document_id)
    assert planted[0].start_char == doc.text.rindex(target["quote"])


def test_21_negative_start_char_is_a_row_problem():
    labels = fx.gold()
    rows = ["case_id,criterion_id,criterion_text,status,document_id,quote,start_char,stance,"
            "support,notes"]  # fmt: skip
    for lab in labels:
        for e in lab.evidence or [None]:
            if e is None:
                rows.append(f"{lab.case_id},{lab.criterion_id},x,{lab.status},,,,,,")
            else:
                start = -5 if lab.case_id == "fx-01-clean" else e.span.start_char
                quote = e.span.quote.replace('"', '""')
                rows.append(f'{lab.case_id},{lab.criterion_id},x,{lab.status},'
                            f'{e.span.document_id},"{quote}",{start},{e.stance},{e.support},'
                            f'{"conflict" if lab.status == "NEEDS_JUDGMENT" else ""}')  # fmt: skip
    with pytest.raises(sheets.SheetError, match="negative"):
        sheets.import_sheet("\n".join(rows) + "\n", fx.cases(), fx.TREE, "dp", date(2026, 11, 1))


def test_22_tx_refusal_is_only_the_patient_declining():
    res, f = _case()
    plan = _plan(_assignment(), res, f)
    tx = next(i for i in plan.items if i.concept == "TX")
    assert "declines" in tx.instruction and "change management" not in tx.instruction


def test_23_run_record_names_no_local_folder():
    args = run.synthea_args(run.DEFAULT_JAR, config.DATA_DIR / "synthea" / "output" / "x",
                            "66-90", 5, 1)  # fmt: skip
    for a in run.relative_args(args):
        assert str(config.REPO_ROOT) not in a and str(Path.home()) not in a


# --- the re-review (Oct 30) ------------------------------------------------------------------


def test_A_shipped_cases_are_checked_against_the_slice_minimums():
    records = [{"pool": "gold", "near_miss": ["NM-ORD-01"], "hard": ["NEAR_MISS"]}] * 40
    with pytest.raises(inj.PlanError, match="F2"):  # order lines don't count
        inj.check_minimums("dev-test", records)
    ok = [{"pool": "gold", "near_miss": ["NM-RF-10"], "hard": ["NEAR_MISS", "COMPOUND"],
           "facts": {"red_flags": ["cancer"] if i % 2 else []}} for i in range(40)]  # fmt: skip
    inj.check_minimums("dev-test", ok)


def test_A_spares_carry_no_planned_injections_of_their_own():
    res, f = _case()
    slot = _assignment(case_id="lbp-00000000a1", order=0)
    spare = _assignment(case_id="lbp-00000000b2", pool="spare", order=40)
    seen = {}

    def fake_generate_case(a, r, facts, hard, client=None):
        seen[a.case_id] = hard
        raise g.GenerationError("reject")

    import policylens.data.notes.generate as gen

    orig = gen.generate_case
    gen.generate_case = fake_generate_case
    try:
        with pytest.raises(inj.PlanError, match="no spare left"):
            g.generate_partition([(slot, res, f)], [(spare, res, f)], 1, log=lambda *_: None)
    finally:
        gen.generate_case = orig
    assert set(seen) == {slot.case_id, spare.case_id}  # the spare was tried with the slot's plan


def test_B_advice_template_requires_no_care():
    res, f = _case(visits=11)
    assert not tpl.BY_ID["NM-CONS-13"].requires(tpl.record(f, res))
    res0, f0 = _case(visits=0)
    f0 = replace(f0, nsaid=None)
    assert tpl.BY_ID["NM-CONS-13"].requires(tpl.Record(f0, None, ()))
    assert "no care" not in tpl.BY_ID["NM-CONS-13"].pattern


@needs_cohort
def test_B_broad_templates_are_capped_lower():
    for partition in ("train", "validation", "dev-test"):
        cases, hard = _partition_plan(partition)
        spans = Counter(t for h in hard.values() for t in h["near_miss"])
        total = sum(spans.values())
        n = len(cases)
        for t, k in spans.items():
            eligible = sum(t in inj._near_miss_options(a, r) for a, r in cases)
            if eligible > inj.BROAD_SHARE * n:
                assert k / total <= 0.23, (partition, t, k, total)  # about 20% of spans


def test_2_a_normal_neuro_exam_is_rf_refuting_evidence_too():
    res, f = _case()
    for i in range(400):
        a = _assignment(case_id=f"lbp-{i:010x}")
        plan = _plan(a, res, f)
        if plan.status["RF"] == "NOT_MET":
            break
    obj = json.loads(_answer(plan, f))
    exam = next(it for it in plan.items if it.concept == "EXAM")
    normal = "Strength, sensation and reflexes are normal in both legs."
    for s in obj["spans"]:
        if s["id"] == exam.id:
            for n in obj["notes"]:
                n["text"] = n["text"].replace(s["quote"], normal)
            s["quote"] = normal
    _, planted = g.realize(plan, tpl.record(f, res), [], json.dumps(obj), a.case_id)
    rf = [p for p in planted if p.concept == "RF" and p.quote == normal]
    assert rf and rf[0].role == "REFUTING"


def test_24_make_copy_drops_conservative_care_near_miss_ids():
    from tests.data.test_pt_missing import _source

    gc, res, f = _source()
    gc.record["near_miss"] = ["NM-CONS-05", "NM-TX-02", "VD-03"]
    copy = ptm.make_copy(gc.case, gc.record, res, f.requested_on)
    assert copy.record["near_miss"] == ["NM-TX-02"]


# --- the second re-review (Oct 30) -----------------------------------------------------------


def test_R1_a_batch_is_a_prefix_of_the_whole_partitions_plan():
    res, f = _case()
    slots = [(_assignment(case_id=f"lbp-{i:010x}", order=i), res, f) for i in range(30)]
    seen = {}

    def fake(a, r, facts, hard, client=None):
        seen[a.case_id] = hard
        return type("G", (), {"case": a, "record": {"hard": hard["hard"], "status": {}}})()

    import policylens.data.notes.generate as gen

    orig, gen.generate_case = gen.generate_case, fake
    try:
        g.generate_partition(slots, [], 5, log=lambda *_: None)
        first = dict(seen)
        seen.clear()
        g.generate_partition(slots, [], 30, log=lambda *_: None)
    finally:
        gen.generate_case = orig
    for cid, hard in first.items():  # the same plan for the first 5, whatever the batch size
        assert seen[cid] == hard


def test_R2_a_spare_with_a_referral_does_not_inherit_tx_not_documented():
    res, f = _case()
    rec = tpl.record(replace(f, treatment="surgery"), res)
    slot = {"hard": ["NOT_DOCUMENTED"], "near_miss": [], "not_documented": "TX"}
    got = inj.inherit_plan(slot, _assignment(), rec)
    assert got["hard"] == ["NOT_DOCUMENTED"] and got["not_documented"] == "EXAM"


def test_R2_shipped_compound_cases_must_keep_both_directions():
    f2 = [{"pool": "gold", "near_miss": ["NM-RF-10"], "hard": ["NEAR_MISS"]}] * 40
    base = {"pool": "silver", "near_miss": [], "hard": ["COMPOUND"]}
    refuting = f2 + [{**base, "facts": {"red_flags": []}}] * 30
    with pytest.raises(inj.PlanError, match="red-flag-present"):
        inj.check_minimums("dev-test", refuting)


def test_R_exam_heading_counts_as_documenting_the_exam():
    res, f = _case()
    plan = _plan(_assignment(), res, f, {"hard": ["NOT_DOCUMENTED"], "near_miss": [],
                                          "not_documented": "EXAM"})  # fmt: skip
    leak = _answer(plan, f, extra_text="\nExam: Vitals stable. In mild distress.")
    with pytest.raises(g.GenerationError, match="EXAM planned silent"):
        g.realize(plan, tpl.record(f, res), [], leak, "lbp-1")


# --- the third re-review (Oct 30) ------------------------------------------------------------


def test_R3_1_a_contradiction_claim_fits_inside_the_episode():
    res, f = _case(visits=4)  # a 60-day episode: 8 weeks
    for i in range(30):
        a = _assignment(case_id=f"lbp-{i:010x}")
        plan = _plan(a, res, f, {"hard": ["CONTRADICTION"], "near_miss": []})
        claim = next(it for it in plan.items if it.injection == "CONTRADICTION"
                     and it.note == "visit")  # fmt: skip
        weeks = int(re.search(r"completed (\d+) weeks", claim.instruction).group(1))
        assert 4 <= weeks <= inj.episode_weeks(f)
    short = replace(f, requested_on=f.onset + timedelta(days=30))  # a 4-week episode
    assert not inj._eligible("CONTRADICTION", _assignment(), tpl.Record(short, None, ()))


def test_R3_2_vital_signs_count_as_exam_findings_when_the_exam_is_silent():
    res, f = _case()
    hard = {"hard": ["NOT_DOCUMENTED"], "near_miss": [], "not_documented": "EXAM"}
    plan = _plan(_assignment(), res, f, hard)
    prompt = g.build_messages(plan, tpl.record(f, res), [])[1]["content"]
    # Never asked for. (notes-v6 names them only to forbid them: leaving them unmentioned in
    # v5 still gave vitals in 7 of 23 exam-silent answers.)
    assert "vital signs within normal limits" not in prompt
    for text in (" Vitals: BP 128/82, HR 72, Temp 98.6.", " Vital signs are within normal limits."):
        with pytest.raises(g.GenerationError, match="EXAM planned silent"):
            g.realize(plan, tpl.record(f, res), [], _answer(plan, f, extra_text=text), "lbp-1")


def test_R3_3_resolved_uti_template_rejects_a_present_tense_symptom():
    res, f = _case()
    f = replace(f, background={**f.background, "resolved_uti": True})
    plan = _plan(_assignment(), res, f, {"hard": ["NEAR_MISS"], "near_miss": ["NM-RF-09"]})
    item = next(it for it in plan.items if it.template_id == "NM-RF-09")
    obj = json.loads(_answer(plan, f))
    present = "Patient reports increased urinary frequency after a cleared bladder infection."
    for s in obj["spans"]:
        if s["id"] == item.id:
            for n in obj["notes"]:
                n["text"] = n["text"].replace(s["quote"], present)
            s["quote"] = present
    with pytest.raises(g.GenerationError, match="says more than its pattern"):
        g.realize(plan, tpl.record(f, res), [], json.dumps(obj), "lbp-1")
