"""Silver leaf rules for tree v1, carrying rubric v1 (docs/specs/silver-labels.md, "Leaf rules";
labeling guide §6): per-leaf red-flag screens (Q4, Q18), the doubtful coded weakness (Q8),
conservative care's onset and short-care rules (Q9, C2), and C15's presumption (Q15). Built on
a small tree shaped like v1 and hand-made charts, as the v0 rule tests are."""

import json

import pytest

from policylens.config import MANIFESTS_DIR, REPO_ROOT
from policylens.labels import silver
from policylens.schemas import CriteriaTree, Criterion, CriterionType
from tests.fixtures import pipeline as fx
from tests.labels.test_silver_rules import GROUPS, _case, _ev, _p, _record

SRC = fx.TREE.root.policy_source
EXAM = "Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit."
CODED = "Condition: Weakness of muscle of lower limb (SNOMED 1137412000)."


def _leaf(cid, ctype=CriterionType.OBJECTIVE):
    return Criterion(id=cid, text=SRC.quote, policy_source=SRC, operator="LEAF", type=ctype,
                     claim=f"claim {cid}")  # fmt: skip


def _tree():
    rf = Criterion(id="T.red_flag", text=SRC.quote, policy_source=SRC, operator="OR", type=None,
                   claim=None, children=[_leaf(c) for c in GROUPS])  # fmt: skip
    root = Criterion(id="T.root", text=SRC.quote, policy_source=SRC, operator="AND", type=None,
                     claim=None, children=[rf, _leaf("T.cons", CriterionType.TEMPORAL),
                                           _leaf("T.aggressive"), _leaf("T.order"),
                                           _leaf("T.question"),
                                           _leaf("T.repeat", CriterionType.JUDGMENT)])  # fmt: skip
    return CriteriaTree.model_validate(
        fx.TREE.model_copy(update={"root": root, "signoffs": []}).model_dump()
    )


MAP = {
    "tree_version": "v0",
    "leaves": {
        **{c: {"concept": "RF", "rule": "red_flag_screen", "group": g, "red_flags": f}
           for c, (g, f) in GROUPS.items()},
        "T.cons": {"concept": "CONS", "rule": "conservative_trial"},
        "T.aggressive": {"concept": "TX", "rule": "presumed_purpose"},
        "T.repeat": {"concept": "IMG", "rule": "none"},
        "T.order": {"concept": "ORD", "rule": "signed_order"},
        "T.question": {"concept": "PURPOSE", "rule": "clinical_question"},
    },
    "templates": {"NM-RF-02": "T.trauma", "NM-RF-03": "T.neuro", "NM-RF-05": "T.neuro"},
}  # fmt: skip
MAP["leaves"]["T.neuro"]["doubtful"] = ["neuro_deficit"]


def _labels(case, rec):
    tree = _tree()
    ms, labels = silver.build([rec], [case], tree, silver.load_map(MAP, tree),
                              templates=silver.load_templates(MAP))  # fmt: skip
    return ms[0], {x.criterion_id: x for x in labels}


def _rec(case, planted, status, flags=(), care="w6_12"):
    r = _record(case, planted, {"CONS": "NOT_DOCUMENTED", "ORD": "NOT_DOCUMENTED",
                                "PURPOSE": "NOT_DOCUMENTED", **status}, flags)  # fmt: skip
    r["facts"]["care_bucket"] = care
    return r


# --- C4-C6: a screen refutes the leaves whose items it names (Q4, Q18) ------------------------


def test_a_partial_denial_refutes_only_the_leaves_it_names():
    quote = "Denies saddle anesthesia and any bowel or bladder changes."
    case = _case(f"Seen for back pain. {quote}")
    rec = _rec(case, [_p(case, quote, "RF", "REFUTING", "NEGATION")], {"RF": "NOT_MET"})
    _, labels = _labels(case, rec)
    assert labels["T.neuro"].status == "NOT_MET"
    assert _ev(labels["T.neuro"]) == [(quote, "REFUTES", "ENTAILED")]
    assert labels["T.trauma"].status == labels["T.cancer"].status == "NOT_DOCUMENTED"
    assert labels["T.trauma"].evidence == []  # silence on trauma, never NOT_MET (D-002)


def test_the_orders_red_flag_field_refutes_every_leaf_whatever_its_words():
    field = "Screen for serious spinal pathology: negative."  # no "red flag", no item named
    case = _case("Seen for back pain.", order=f"Clinical question: Assess for disc herniation.\n"
                                              f"{field}")  # fmt: skip
    p = dict(_p(case, field, "RF", "REFUTING"), item="RF-screen")
    _, labels = _labels(case, _rec(case, [p], {"RF": "NOT_MET"}))
    for c in GROUPS:
        assert labels[c].status == "NOT_MET" and _ev(labels[c]) == [(field, "REFUTES", "ENTAILED")]


def test_a_sentence_naming_no_item_is_silence():
    quote = "Review of systems otherwise negative."
    case = _case(f"Seen for back pain. {quote}")
    _, labels = _labels(case, _rec(case, [_p(case, quote, "RF", "REFUTING")], {"RF": "NOT_MET"}))
    assert all(labels[c].status == "NOT_DOCUMENTED" and not labels[c].evidence for c in GROUPS)


def test_a_screen_of_other_items_beside_a_present_one_leaves_the_leaf_met():
    flag, screen = "Reports new urinary retention.", "Denies saddle anesthesia."
    case = _case(f"Seen for back pain. {flag} {screen}")
    rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING"), _p(case, screen, "RF", "REFUTING")],
               {"RF": "MET"}, flags=["cauda_equina"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.neuro"].status == "MET"
    assert (screen, "REFUTES", "ENTAILED") in _ev(labels["T.neuro"])  # rubric v1: it stays


# --- C6's weakness (Q8; Track A, Nov 1) -------------------------------------------------------


def test_a_coded_weakness_alone_is_a_doubtful_red_flag():
    report = "He notes weakness in his leg."
    case = _case(f"Seen for back pain. {report}", record_lines=[CODED])
    rec = _rec(case, [_p(case, report, "RF", "SUPPORTING"), _p(case, CODED, "RF", "SUPPORTING")],
               {"RF": "MET"}, flags=["neuro_deficit"])  # fmt: skip
    _, labels = _labels(case, rec)
    neuro = labels["T.neuro"]
    assert neuro.status == "NEEDS_JUDGMENT"  # the nurse decides (D-021), never records
    assert {(e.stance, e.support) for e in neuro.evidence} == {("SUPPORTS", "NOT_ENTAILED")}


def test_the_exam_result_settles_c6_and_the_rest_is_quoted_not_entailed():
    report = "He notes weakness in his leg."
    case = _case(f"Seen for back pain. {report}", record_lines=[CODED, EXAM])
    exam = dict(_p(case, EXAM, "RF", "SUPPORTING"), item="RF-exam")
    rec = _rec(case, [_p(case, report, "RF", "SUPPORTING"), _p(case, CODED, "RF", "SUPPORTING"),
                      exam], {"RF": "MET"}, flags=["neuro_deficit"])  # fmt: skip
    m, labels = _labels(case, rec)
    assert labels["T.neuro"].status == "MET"
    assert _ev(labels["T.neuro"]) == sorted([(EXAM, "SUPPORTS", "ENTAILED"),
                                             (CODED, "SUPPORTS", "NOT_ENTAILED"),
                                             (report, "SUPPORTS", "NOT_ENTAILED")])  # fmt: skip
    [c6] = [c for c in m.criteria if c.criterion_id == "T.neuro"]
    assert [p.span.quote for p in c6.planted] == [EXAM]


def test_a_cauda_equina_sign_is_never_doubtful():
    case = _case("Seen for back pain.", record_lines=["Condition: Cauda equina syndrome."])
    rec = _rec(case, [_p(case, "Condition: Cauda equina syndrome.", "RF", "SUPPORTING")],
               {"RF": "MET"}, flags=["cauda_equina"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.neuro"].status == "MET"


def test_minor_trauma_settles_c4_only_with_the_bone_risk_in_the_same_quote():
    # Teja's part 2, item 2 (rubric v1 rule 1, Q7, Q17): a fall and a separate bone-risk line
    # don't add up, so C4 is NEEDS_JUDGMENT and both quotes NOT_ENTAILED; a fall in an
    # osteoporotic patient, in one quote, settles it; major trauma settles it alone
    fall, risk = "Fell on the ice last week.", "Condition: Osteoporosis (SNOMED 64859006)."
    case = _case(f"Seen for back pain. {fall}", record_lines=[risk])
    rec = _rec(case, [_p(case, fall, "RF", "SUPPORTING"), _p(case, risk, "RF", "SUPPORTING")],
               {"RF": "MET"}, flags=["trauma_osteoporosis"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.trauma"].status == "NEEDS_JUDGMENT"
    assert _ev(labels["T.trauma"]) == sorted([(fall, "SUPPORTS", "NOT_ENTAILED"),
                                              (risk, "SUPPORTS", "NOT_ENTAILED")])  # fmt: skip
    for one in (
        "Fell on the ice last week despite known osteoporosis.",
        "Back pain since a motor vehicle collision on Monday.",
    ):
        case = _case(f"Seen for back pain. {one}")
        rec = _rec(case, [_p(case, one, "RF", "SUPPORTING")], {"RF": "MET"},
                   flags=["trauma_osteoporosis"])  # fmt: skip
        _, labels = _labels(case, rec)
        assert labels["T.trauma"].status == "MET"
        assert _ev(labels["T.trauma"]) == [(one, "SUPPORTS", "ENTAILED")]


def test_a_doubtful_flag_doesnt_settle_c15_unless_treatment_does():
    case = _case("Seen for back pain.", record_lines=[CODED])
    rec = _rec(case, [_p(case, CODED, "RF", "SUPPORTING")], {"RF": "MET"},
               flags=["neuro_deficit"])  # fmt: skip
    m = dict(MAP, leaves=dict(MAP["leaves"]))
    m["leaves"]["T.aggressive"] = {"concept": "TX", "rule": "presumed_purpose",
                                   "doubtful": ["neuro_deficit"]}  # fmt: skip
    tree = _tree()
    _, labels = silver.build([rec], [case], tree, silver.load_map(m, tree),
                             templates=silver.load_templates(m))  # fmt: skip
    c15 = next(x for x in labels if x.criterion_id == "T.aggressive")
    assert c15.status == "NEEDS_JUDGMENT"  # to the nurse, never a records request (D-021)
    assert {(e.stance, e.support) for e in c15.evidence} == {("SUPPORTS", "NOT_ENTAILED")}


def test_doubtful_flags_must_be_among_the_leafs_red_flags():
    bad = json.loads(json.dumps(MAP))
    bad["leaves"]["T.neuro"]["doubtful"] = ["cancer"]
    with pytest.raises(silver.SilverError, match="doubtful flags"):
        silver.load_map(bad, _tree())


# --- C2: onset under four weeks, and short care (Q9) -------------------------------------------

ONSET = "Condition: Sciatica (SNOMED 23056005).\nOnset: 2026-10-20."


def test_symptoms_under_four_weeks_are_not_met_citing_the_onset():
    case = _case("Seen for back pain.", record_lines=[ONSET])
    p = dict(_p(case, ONSET, "CONS", "REFUTING"), item="CONS-onset")
    _, labels = _labels(case, _rec(case, [p], {"CONS": "NOT_MET"}, care="none"))
    assert labels["T.cons"].status == "NOT_MET"
    assert _ev(labels["T.cons"]) == [(ONSET, "REFUTES", "ENTAILED")]


def test_short_care_with_longer_symptoms_is_not_documented():
    pt = "PT for low back pain: 2 sessions, Oct 1 to Oct 8, 2026, 1 week"
    case = _case("Seen for back pain.", record_lines=[pt])
    rec = _rec(case, [_p(case, pt, "CONS", "REFUTING")], {"CONS": "NOT_MET"}, care="under_4")
    m, labels = _labels(case, rec)
    assert labels["T.cons"].status == "NOT_DOCUMENTED"
    assert _ev(labels["T.cons"]) == [(pt, "REFUTES", "NOT_ENTAILED")]
    assert next(c for c in m.criteria if c.criterion_id == "T.cons").planted == []


def test_no_care_tried_stays_not_met():
    quote = "Has not tried physical therapy, medication or home exercises."
    case = _case(f"Seen for back pain. {quote}")
    rec = _rec(case, [_p(case, quote, "CONS", "REFUTING", "NEGATION", "NEG-05")],
               {"CONS": "NOT_MET"}, care="none")  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.cons"].status == "NOT_MET"


# --- C15: the presumption (Q15) ----------------------------------------------------------------


def test_treatment_ruled_out_is_not_met_even_without_the_clinical_question():
    quote = "She does not want surgery or injections."
    case = _case(f"Seen for back pain. {quote}", order="Ordered by: treating physician.")
    rec = _rec(
        case, [_p(case, quote, "TX", "REFUTING")], {"TX": "NOT_MET", "PURPOSE": "NOT_DOCUMENTED"}
    )
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "NOT_MET"
    assert _ev(labels["T.aggressive"]) == [(quote, "REFUTES", "ENTAILED")]


def test_a_treatment_plan_is_met_and_the_clinical_question_isnt_cited():
    quote = "Referred to spine surgery; MRI needed first."
    q = "Clinical question: Guide surgical planning."
    case = _case(f"Seen for back pain. {quote}", order=q)
    rec = _rec(case, [_p(case, quote, "TX", "SUPPORTING"), _p(case, q, "PURPOSE", "SUPPORTING")],
               {"TX": "MET", "PURPOSE": "MET"})  # fmt: skip
    _, labels = _labels(case, rec)
    assert _ev(labels["T.aggressive"]) == [(quote, "SUPPORTS", "ENTAILED")]
    assert labels["T.question"].status == "MET"  # a treatment decision waits on the MRI (C10)


def test_a_red_flag_is_another_purpose_citing_the_flag():
    flag = "Reports unintentional weight loss of 12 pounds."
    case = _case(f"Seen for back pain. {flag}")
    rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING")], {"RF": "MET"}, flags=["cancer"])
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "MET"
    assert _ev(labels["T.aggressive"]) == [(flag, "SUPPORTS", "ENTAILED")]


# --- the committed v1 files ------------------------------------------------------------------


def test_the_v1_concept_map_maps_the_frozen_tree():
    tree = CriteriaTree.model_validate_json(
        (REPO_ROOT / "data" / "criteria" / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    m = json.loads((MANIFESTS_DIR / "concept_map.v1.json").read_text(encoding="utf-8"))
    leaf_map = silver.load_map(m, tree)
    assert {r.rule for r in leaf_map.values()} >= {"red_flag_screen", "conservative_trial",
                                                    "presumed_purpose"}  # fmt: skip
    assert leaf_map["C6.rf_neurologic"].doubtful == ("neuro_deficit",)


def test_every_committed_silver_quote_is_in_its_case():
    # silver_dev.jsonl must be rewritten whenever the cases are rebuilt (G1, G3)
    from policylens import config
    from policylens.data import cases as case_io

    docs = {}
    for p in silver.DEV_PARTITIONS:
        for c in case_io.read_cases(case_io.dev_path(p)):
            docs.update({d.document_id: d.text for d in c.documents})
    for line in config.SILVER_DEV.read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        for e in x["evidence"]:
            s = e["span"]
            assert docs[s["document_id"]][s["start_char"] : s["end_char"]] == s["quote"]


# --- the holdout command prints counts only (D-031); files in tmp_path only ---------------------


def _holdout(tmp_path, rec, case):
    from policylens.data import cases as case_io

    tree = _tree()
    (tmp_path / "generation.jsonl").write_text(json.dumps(rec) + "\n")
    hold_case = case.model_copy(update={"split": "holdout"})
    case_io.write_holdout_cases([hold_case], root=tmp_path)
    paths = {
        "records": tmp_path / "generation.jsonl",
        "cases": tmp_path / "holdout.jsonl",
        "manifests": tmp_path / "manifests.jsonl",
        "out": tmp_path / "silver.jsonl",
    }
    return tree, paths


def test_the_holdout_command_refuses_inside_claude_code_and_prints_counts_only(tmp_path):
    flag = "Reports unintentional weight loss of 12 pounds."
    case = _case(f"Seen for back pain. {flag}")
    rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING")], {"RF": "MET"}, flags=["cancer"])
    tree, paths = _holdout(tmp_path, rec, case)
    leaf_map, templates = silver.load_map(MAP, tree), silver.load_templates(MAP)
    with pytest.raises(SystemExit, match="outside Claude Code"):
        silver.holdout_silver(tree, leaf_map, templates, None, **paths,
                              environ={"CLAUDECODE": "1"})  # fmt: skip
    said = []
    silver.holdout_silver(tree, leaf_map, templates, None, **paths, environ={}, say=said.append)
    assert said == [f"holdout: 1 manifests, {len(tree.leaves())} silver labels"]
    assert paths["out"].exists() and paths["manifests"].exists()


def test_a_holdout_refusal_names_no_case_leaf_or_status(tmp_path):
    flag = "Reports unintentional weight loss of 12 pounds."
    case = _case(f"Seen for back pain. {flag}")
    bad = _rec(case, [_p(case, flag, "RF", "REFUTING")], {"RF": "MET"}, flags=["cancer"])
    tree, paths = _holdout(tmp_path, bad, case)
    with pytest.raises(SystemExit) as e:
        silver.holdout_silver(tree, silver.load_map(MAP, tree), silver.load_templates(MAP), None,
                              **paths, environ={})  # fmt: skip
    msg = str(e.value)
    assert "nothing written" in msg and "problems" in msg
    assert not any(x in msg for x in (case.case_id, "T.", "MET", "SUPPORTING", "weight"))
    assert not paths["out"].exists() and not paths["manifests"].exists()


def test_the_silver_command_refuses_an_unfrozen_tree(tmp_path, monkeypatch):
    tree = tmp_path / "tree.json"
    tree.write_text(fx.TREE.model_copy(update={"tree_version": "v9"}).model_dump_json())
    monkeypatch.setattr("sys.argv", ["silver", "--tree", str(tree), "--concept-map",
                                     str(MANIFESTS_DIR / "concept_map.v1.json")])  # fmt: skip
    with pytest.raises(SystemExit, match="isn't frozen"):
        silver.main()


# --- silver reads every bank's order wording the same way (D-034; Track A's review) ------------


FLAG_QUOTE = {
    "cancer": "History of cancer.",
    "infection": "Recent bacterial infection.",
    "weight_loss_night": "Unexplained weight loss.",
    "neuro_deficit": "Leg weakness.",
    "cauda_equina": "Cauda equina syndrome.",
    "trauma_osteoporosis": "Fell at home.",
}


def test_silver_reads_bank_a_and_bank_b_orders_alike():
    # The train audit sees bank A only, so silver must not depend on which bank wrote the
    # order: the same case in a tuning and a scored partition gives the same leaf plans
    # (statuses, roles, items), and together the orders use every unformatted wording. The
    # one exception is D-040's C10: only bank A deals a question characterizing an
    # established diagnosis, so there validation's C10 is NOT_DOCUMENTED (datasheet).
    from dataclasses import replace
    from datetime import date

    from policylens.data.notes import order
    from tests.data.test_notes import _case as notes_case
    from tests.data.test_order import _record as order_record

    tree = CriteriaTree.model_validate_json(
        (REPO_ROOT / "data" / "criteria" / "criteria_tree.v1.json").read_text(encoding="utf-8")
    )
    m = json.loads((MANIFESTS_DIR / "concept_map.v1.json").read_text(encoding="utf-8"))
    leaf_map, templates = silver.load_map(m, tree), silver.load_templates(m)
    _, base = notes_case()
    facts = [replace(base, red_flags=[f], prior_mri=None) for f in
             ("cancer", "infection", "weight_loss_night", "neuro_deficit", "cauda_equina",
              "trauma_osteoporosis")]  # fmt: skip
    facts += [replace(base, red_flags=[], treatment=t, radicular=r, prior_mri=p)
              for t in ("surgery", "injection", "none") for r in (True, False)
              for p in (None, date(2024, 10, 19))]  # fmt: skip
    seen = {"A": "", "B": ""}
    established = 0
    for i in range(60):
        cid = f"lbp-{i:010x}"
        for f in facts:
            for variant in ("signed", "NM-ORD-01", "NM-ORD-02"):
                rf = "MET" if f.red_flags else "NOT_MET"
                tx = "MET" if f.treatment != "none" else "NOT_MET"
                plans, texts = {}, {}
                for partition in ("validation", "dev-test"):
                    o = order.build(cid, partition, f, tx_status=tx, variant=variant,
                                    notes_text="", record_docs=order_record(
                                        f.prior_mri is not None, cid), rf_status=rf)  # fmt: skip
                    seen[order.bank(partition)] += o.doc.text
                    texts[partition] = o.doc.text.lower()
                    flag = [
                        {
                            "concept": "RF",
                            "item": "P1",
                            "role": "SUPPORTING",
                            "injection": "NONE",
                            "template_id": None,
                            "document_id": "n",
                            "start_char": 0,
                            "end_char": 1,
                            "quote": FLAG_QUOTE[x],
                        }
                        for x in f.red_flags
                    ]  # what the generator plants for a flag
                    rec = {"case_id": cid, "planted": [vars(s) for s in o.spans] + flag,
                           "status": {"RF": rf, "CONS": "MET", "TX": tx, "EXAM": "MET",
                                      "ORD": "MET" if variant == "signed" else "NOT_MET",
                                      **o.status},
                           "facts": {"red_flags": f.red_flags, "care_bucket": "w6_12"}}  # fmt: skip
                    plans[partition] = {
                        cid_: (
                            lp.status,
                            lp.doubtful,
                            sorted((p["concept"], p["role"], p["item"]) for p in lp.planted),
                        )
                        for cid_, lp in silver.plans(rec, leaf_map, templates).items()
                    }
                if any(w[:-1].lower() in texts["validation"]
                       for w in order.ESTABLISHED_QUESTIONS):  # fmt: skip
                    assert plans["validation"]["C10.treatment_change"][0] == "NOT_DOCUMENTED"
                    established += 1
                    assert plans["dev-test"]["C10.treatment_change"][0] == "MET"
                    for p_ in plans.values():
                        p_.pop("C10.treatment_change")
                assert plans["validation"] == plans["dev-test"], (cid, f.red_flags, variant)
    assert established  # the exception is real, and nothing else differs
    for slot, words in order.WORDINGS.items():
        for w in words:
            if "{" not in w:
                bank = "A" if w in order.BANKS[slot]["A"] else "B"
                assert w in seen[bank], (slot, w)


# --- Track A's part-2 review of silver (PR #8) and D-040 --------------------------------------


def test_nm_rf_05_and_an_n_near_miss_template_dont_settle_their_leaf():
    # item 1 made NM-RF-05 (gold R) a screen of C6; Teja's V6a ruling (Nov 9, re-audit) makes
    # it REFUTES/NOT_ENTAILED, so it settles nothing. NM-RF-03 (gold N) stays a near-miss.
    quote = "Strength was checked and is not reduced in either leg."
    case = _case(f"Seen for back pain. {quote}")
    for t, status, ev in (("NM-RF-05", "NOT_DOCUMENTED", "REFUTES/NOT_ENTAILED"),
                          ("NM-RF-03", "NOT_DOCUMENTED", "SUPPORTS/NOT_ENTAILED")):  # fmt: skip
        role = "REFUTING" if t == "NM-RF-05" else "NEAR_MISS"
        rec = _rec(case, [_p(case, quote, "RF", role, "NEAR_MISS", t)], {"RF": "NOT_MET"})
        _, labels = _labels(case, rec)
        assert labels["T.neuro"].status == status, t
        assert [f"{x}/{y}" for _, x, y in _ev(labels["T.neuro"])] == [ev], t


def test_c10_is_not_documented_on_a_question_characterizing_an_established_diagnosis():
    # item 3, D-040; a red-flag finding's cause and a suspected diagnosis stay MET (D-044)
    for q, status in (("Clinical question: Characterize degenerative disc disease of the lumbar "
                       "spine.", "NOT_DOCUMENTED"),
                      ("Clinical question: Assess the extent of degenerative disc disease.",
                       "NOT_DOCUMENTED"),
                      ("Clinical question: Evaluate the cause of lower limb weakness.", "MET"),
                      ("Clinical question: Assess for disc herniation.", "MET")):  # fmt: skip
        case = _case("Seen for back pain.", order=q)
        rec = _rec(case, [_p(case, q, "PURPOSE", "SUPPORTING")], {"PURPOSE": "MET"})
        _, labels = _labels(case, rec)
        support = "ENTAILED" if status == "MET" else "NOT_ENTAILED"
        assert labels["T.question"].status == status, q
        assert _ev(labels["T.question"]) == [(q, "SUPPORTS", support)], q


def test_c8_settles_on_the_signature_and_an_undated_one_is_not_documented():
    # the audit's C8 finding: the ordering-provider line is SUPPORTS/NOT_ENTAILED; item 4: a
    # signature with no date (NM-ORD-02) is NOT_DOCUMENTED; a pending one stays NOT_MET
    by, signed = "Ordering physician: primary care.", "Signed and dated 2026-10-01."
    for sig, role, t, status, sig_ev in (
            (signed, "SUPPORTING", None, "MET", ("SUPPORTS", "ENTAILED")),
            ("Signed (date missing).", "REFUTING", "NM-ORD-02", "NOT_DOCUMENTED",
             ("REFUTES", "NOT_ENTAILED")),
            ("Order entered 2026-10-01; signature pending.", "REFUTING", "NM-ORD-01", "NOT_MET",
             ("REFUTES", "ENTAILED"))):  # fmt: skip
        case = _case("Seen for back pain.", order=f"{by}\n{sig}")
        p_by = dict(_p(case, by, "ORD", "SUPPORTING"), item="ORD-by")
        p_sig = dict(_p(case, sig, "ORD", role, "NEAR_MISS" if t else "NONE", t), item="ORD-sig")
        rec = _rec(case, [p_by, p_sig], {"ORD": "MET" if role == "SUPPORTING" else "NOT_MET"})
        _, labels = _labels(case, rec)
        assert labels["T.order"].status == status, t
        assert _ev(labels["T.order"]) == sorted([(by, "SUPPORTS", "NOT_ENTAILED"),
                                                 (sig, *sig_ev)]), t  # fmt: skip


def test_c2_needs_care_and_persisting_symptoms_in_one_quote():
    # item 5, D-040: the rendered care-plan line alone is SUPPORTS/NOT_ENTAILED
    plan = "PT for low back pain: 19 sessions, Nov 4, 2025 to Jan 6, 2026, 9 weeks"
    note = "The patient has completed 9 weeks of physical therapy without clinical improvement."
    case = _case("Seen for back pain.", record_lines=[plan])
    rec = _rec(case, [_p(case, plan, "CONS", "SUPPORTING")], {"CONS": "MET"})
    _, labels = _labels(case, rec)
    assert labels["T.cons"].status == "NOT_DOCUMENTED"
    assert _ev(labels["T.cons"]) == [(plan, "SUPPORTS", "NOT_ENTAILED")]
    case = _case(f"Seen for back pain. {note}", record_lines=[plan])
    rec = _rec(case, [_p(case, plan, "CONS", "SUPPORTING"), _p(case, note, "CONS", "SUPPORTING")],
               {"CONS": "MET"})  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.cons"].status == "MET"
    assert _ev(labels["T.cons"]) == sorted([(plan, "SUPPORTS", "NOT_ENTAILED"),
                                            (note, "SUPPORTS", "ENTAILED")])  # fmt: skip


def test_c15_cites_only_the_spans_that_settle_the_flags_leaf():
    # item 6: a fall without the bone risk doesn't settle C4, so C15 doesn't cite it, and with
    # treatment unsettled C15 is doubtful too (item 2); a settled flag is cited alone
    fall, risk = "Fell on the ice last week.", "Condition: Osteoporosis (SNOMED 64859006)."
    case = _case(f"Seen for back pain. {fall}", record_lines=[risk])
    rec = _rec(case, [_p(case, fall, "RF", "SUPPORTING"), _p(case, risk, "RF", "SUPPORTING")],
               {"RF": "MET"}, flags=["trauma_osteoporosis"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "NEEDS_JUDGMENT"
    flag, report = "Reports unintentional weight loss of 12 pounds.", "He feels tired."
    case = _case(f"Seen for back pain. {flag} {report}")
    rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING"), _p(case, report, "RF", "SUPPORTING")],
               {"RF": "MET"}, flags=["cancer"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "MET"
    assert _ev(labels["T.aggressive"]) == [(flag, "SUPPORTS", "ENTAILED")]


def test_a_normal_exam_is_a_screen_of_c6():
    # item 7 (Q18): it refutes C6 even with no red-flag sentence beside it
    exam = "Normal strength, sensation and reflexes in both legs."
    case = _case(f"Seen for back pain. {exam}")
    rec = _rec(case, [_p(case, exam, "EXAM", "SUPPORTING")], {"EXAM": "MET"})
    _, labels = _labels(case, rec)
    assert labels["T.neuro"].status == "NOT_MET"
    assert _ev(labels["T.neuro"]) == [(exam, "REFUTES", "ENTAILED")]
    assert labels["T.trauma"].status == "NOT_DOCUMENTED"  # it names no trauma item


# --- Track A's PR #12 review: C4's bone risk, C6's normal exam, C8's undated order -------------


@pytest.mark.parametrize("risk", ["no history of osteoporosis", "DEXA last year was normal"])
def test_a_fall_with_the_bone_risk_ruled_out_in_its_quote_refutes_c4(risk):
    # Q7, Q17: a ruled-out risk beside minor trauma is NOT_MET, not MET; with no flag documented,
    # C15 follows treatment instead of going to the nurse
    quote = f"Fell on the ice last week; {risk}."
    case = _case(f"Seen for back pain. {quote}")
    rec = _rec(case, [_p(case, quote, "RF", "SUPPORTING")], {"RF": "MET"},
               flags=["trauma_osteoporosis"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.trauma"].status == "NOT_MET"
    assert _ev(labels["T.trauma"]) == [(quote, "REFUTES", "ENTAILED")]
    assert labels["T.aggressive"].status == "NOT_DOCUMENTED"


@pytest.mark.parametrize("mention", ["after an epidural steroid injection in 2024",
                                     "takes nonsteroidal anti-inflammatories"])  # fmt: skip
def test_a_steroid_injection_or_an_nsaid_isnt_a_bone_risk(mention):
    # Q7 means long-term steroid use: these leave minor trauma doubtful (NEEDS_JUDGMENT)
    quote = f"Fell on the ice last week, {mention}."
    case = _case(f"Seen for back pain. {quote}")
    rec = _rec(case, [_p(case, quote, "RF", "SUPPORTING")], {"RF": "MET"},
               flags=["trauma_osteoporosis"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.trauma"].status == "NEEDS_JUDGMENT"
    assert silver.BONE_RISK.search("on long-term steroid therapy")  # the real risk still counts


def test_a_short_fall_isnt_major_trauma_but_a_ladder_fall_is():
    for quote, status in (("Fell 2 feet off a curb yesterday.", "NEEDS_JUDGMENT"),
                          ("Fell about ten feet from a ladder yesterday.", "MET")):  # fmt: skip
        case = _case(f"Seen for back pain. {quote}")
        rec = _rec(case, [_p(case, quote, "RF", "SUPPORTING")], {"RF": "MET"},
                   flags=["trauma_osteoporosis"])  # fmt: skip
        _, labels = _labels(case, rec)
        assert labels["T.trauma"].status == status, quote


@pytest.mark.parametrize("exam", ["Abnormal sensation over the left lateral foot.",
                                  "Decreased sensation in the left L5 dermatome; reflexes "
                                  "symmetric."])  # fmt: skip
def test_an_abnormal_exam_or_a_deficit_beside_a_normal_item_isnt_a_c6_screen(exam):
    case = _case(f"Seen for back pain. {exam}")
    rec = _rec(case, [_p(case, exam, "EXAM", "SUPPORTING")], {"EXAM": "MET"})
    _, labels = _labels(case, rec)
    assert labels["T.neuro"].status == "NOT_DOCUMENTED" and labels["T.neuro"].evidence == []


def test_an_undated_signature_keeps_other_order_spans_quoted_not_entailed():
    # NM-ORD-02: nothing settles C8, and no other ORD span drops out of the evidence
    other, sig = "Ordered for chronic low back pain.", "Signed (date missing)."
    case = _case("Seen for back pain.", order=f"{other}\n{sig}")
    p_other = dict(_p(case, other, "ORD", "SUPPORTING"), item="ORD-note")
    p_sig = dict(_p(case, sig, "ORD", "REFUTING", "NEAR_MISS", "NM-ORD-02"), item="ORD-sig")
    _, labels = _labels(case, _rec(case, [p_other, p_sig], {"ORD": "NOT_MET"}))
    assert labels["T.order"].status == "NOT_DOCUMENTED"
    assert _ev(labels["T.order"]) == sorted([(other, "SUPPORTS", "NOT_ENTAILED"),
                                             (sig, "REFUTES", "NOT_ENTAILED")])  # fmt: skip


def test_a_denied_deficit_beside_a_normal_exam_is_still_a_c6_screen():
    exam = "No focal neurological deficits; strength and sensation intact in both legs."
    case = _case(f"Seen for back pain. {exam}")
    rec = _rec(case, [_p(case, exam, "EXAM", "SUPPORTING")], {"EXAM": "MET"})
    _, labels = _labels(case, rec)
    assert labels["T.neuro"].status == "NOT_MET"
    assert _ev(labels["T.neuro"]) == [(exam, "REFUTES", "ENTAILED")]


# --- Teja's rulings on the re-audit (Nov 9; spec, Nov 12 update) ------------------------------


def test_v1_a_record_line_naming_no_surgery_or_injection_doesnt_settle_c15():
    referral = "Referral: Referral to orthopedic service (SNOMED 183545006)."
    case = _case("Seen for back pain.", record_lines=[referral])
    rec = _rec(case, [_p(case, referral, "TX", "SUPPORTING")], {"TX": "MET"})
    m, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "NOT_DOCUMENTED"
    assert _ev(labels["T.aggressive"]) == [(referral, "SUPPORTS", "NOT_ENTAILED")]
    assert next(c for c in m.criteria if c.criterion_id == "T.aggressive").planted == []
    # one naming the procedure, or a note's plan beside the referral, still settles it
    surgery = "Referral: Referral to spinal surgeon for lumbar decompression."
    plan = "Plans epidural steroid injection at L5-S1."
    case = _case(f"Seen for back pain. {plan}", record_lines=[referral, surgery])
    rec = _rec(case, [_p(case, referral, "TX", "SUPPORTING"), _p(case, surgery, "TX",
                                                                 "SUPPORTING"),
                      _p(case, plan, "TX", "SUPPORTING")], {"TX": "MET"})  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "MET"
    assert _ev(labels["T.aggressive"]) == sorted([(referral, "SUPPORTS", "NOT_ENTAILED"),
                                                  (surgery, "SUPPORTS", "ENTAILED"),
                                                  (plan, "SUPPORTS", "ENTAILED")])  # fmt: skip


def test_v4_c10_cites_the_plan_that_waits_on_the_mri():
    plan = "Will decide on injection versus surgical referral once the MRI results are back."
    other = "Continue home exercises."
    q = "Clinical question: Assess for disc herniation."
    # with the order's question: MET, both cited
    case = _case(f"Seen for back pain. {plan} {other}", order=q)
    rec = _rec(
        case,
        [
            _p(case, plan, "TX", "SUPPORTING"),
            _p(case, other, "TX", "SUPPORTING"),
            _p(case, q, "PURPOSE", "SUPPORTING"),
        ],
        {"TX": "MET", "PURPOSE": "MET"},
    )
    _, labels = _labels(case, rec)
    assert labels["T.question"].status == "MET"
    assert _ev(labels["T.question"]) == sorted([(q, "SUPPORTS", "ENTAILED"),
                                                (plan, "SUPPORTS", "ENTAILED")])  # fmt: skip
    # the order has no question: the plan settles C10
    case = _case(f"Seen for back pain. {plan}", order="Ordered by: treating physician.")
    rec = _rec(case, [_p(case, plan, "TX", "SUPPORTING")],
               {"TX": "MET", "PURPOSE": "NOT_DOCUMENTED"})  # fmt: skip
    m, labels = _labels(case, rec)
    assert labels["T.question"].status == "MET"
    assert _ev(labels["T.question"]) == [(plan, "SUPPORTS", "ENTAILED")]
    assert [p.role for c in m.criteria if c.criterion_id == "T.question"
            for p in c.planted] == ["SUPPORTING"]  # fmt: skip


def test_v4_a_plan_waiting_on_the_mri_settles_c10_beside_an_established_diagnosis_question():
    # Teja, Nov 12: the plan is SUPPORTS/ENTAILED and C10 MET; the question that only
    # characterizes an established diagnosis stays SUPPORTS/NOT_ENTAILED (D-040)
    plan = "Will decide on injection versus surgical referral once the MRI results are back."
    other = "Continue home exercises."
    est = "Clinical question: Characterize degenerative disc disease of the lumbar spine."
    case = _case(f"Seen for back pain. {plan} {other}", order=est)
    rec = _rec(
        case,
        [
            _p(case, plan, "TX", "SUPPORTING"),
            _p(case, other, "TX", "SUPPORTING"),
            _p(case, est, "PURPOSE", "SUPPORTING"),
        ],
        {"TX": "MET", "PURPOSE": "MET"},
    )
    m, labels = _labels(case, rec)
    assert labels["T.question"].status == "MET"
    assert _ev(labels["T.question"]) == sorted([(est, "SUPPORTS", "NOT_ENTAILED"),
                                                (plan, "SUPPORTS", "ENTAILED")])  # fmt: skip
    [c10] = [c for c in m.criteria if c.criterion_id == "T.question"]
    assert [(p.span.quote, p.role) for p in c10.planted] == [(plan, "SUPPORTING")]
    # with no such plan, the question alone leaves C10 NOT_DOCUMENTED
    case = _case(f"Seen for back pain. {other}", order=est)
    rec = _rec(case, [_p(case, other, "TX", "SUPPORTING"), _p(case, est, "PURPOSE", "SUPPORTING")],
               {"TX": "MET", "PURPOSE": "MET"})  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.question"].status == "NOT_DOCUMENTED"
    assert _ev(labels["T.question"]) == [(est, "SUPPORTS", "NOT_ENTAILED")]


def test_v5_the_onset_alone_settles_c2_and_short_care_is_not_entailed():
    pt = "PT for low back pain: 2 sessions, Oct 21 to Oct 28, 2026, 1 week"
    case = _case("Seen for back pain.", record_lines=[ONSET, pt])
    onset = dict(_p(case, ONSET, "CONS", "REFUTING"), item="CONS-onset")
    rec = _rec(case, [onset, _p(case, pt, "CONS", "REFUTING")], {"CONS": "NOT_MET"},
               care="under_4")  # fmt: skip
    m, labels = _labels(case, rec)
    assert labels["T.cons"].status == "NOT_MET"
    assert _ev(labels["T.cons"]) == sorted([(ONSET, "REFUTES", "ENTAILED"),
                                            (pt, "REFUTES", "NOT_ENTAILED")])  # fmt: skip
    assert [p.span.quote for c in m.criteria if c.criterion_id == "T.cons"
            for p in c.planted] == [ONSET]  # fmt: skip


def test_v5_a_denial_of_all_care_stays_entailed_and_one_beside_a_started_drug_does_not():
    # Teja, Nov 13: V5 covers the short-care quotes only
    denial = "Has not tried physical therapy, medication or home exercises for this pain."
    case = _case(f"Seen for back pain. {denial}", record_lines=[ONSET])
    onset = dict(_p(case, ONSET, "CONS", "REFUTING"), item="CONS-onset")
    rec = _rec(case, [onset, _p(case, denial, "CONS", "REFUTING", "NEGATION")],
               {"CONS": "NOT_MET"}, care="none")  # fmt: skip
    m, labels = _labels(case, rec)
    assert labels["T.cons"].status == "NOT_MET"
    assert _ev(labels["T.cons"]) == sorted([(ONSET, "REFUTES", "ENTAILED"),
                                            (denial, "REFUTES", "ENTAILED")])  # fmt: skip
    assert sorted(p.span.quote for c in m.criteria if c.criterion_id == "T.cons"
                  for p in c.planted) == sorted([ONSET, denial])  # fmt: skip
    # with a drug started, the denial leaves it out: both quotes are short care
    partial, drug = (
        "Has not tried physical therapy or home exercises.",
        "Started naproxen 5 days ago.",
    )
    case = _case(f"Seen for back pain. {partial} {drug}", record_lines=[ONSET])
    onset = dict(_p(case, ONSET, "CONS", "REFUTING"), item="CONS-onset")
    rec = _rec(case, [onset, _p(case, partial, "CONS", "REFUTING", "NEGATION"),
                      _p(case, drug, "CONS", "REFUTING")], {"CONS": "NOT_MET"},
               care="none")  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.cons"].status == "NOT_MET"
    assert _ev(labels["T.cons"]) == sorted([(ONSET, "REFUTES", "ENTAILED"),
                                            (partial, "REFUTES", "NOT_ENTAILED"),
                                            (drug, "REFUTES", "NOT_ENTAILED")])  # fmt: skip


def test_v7_a_patients_report_beside_a_coded_condition_is_not_entailed_on_c6_and_c15():
    coded, report = "Condition: Cauda equina syndrome.", "Reports new urinary retention."
    case = _case(f"Seen for back pain. {report}", record_lines=[coded])
    rec = _rec(case, [_p(case, coded, "RF", "SUPPORTING"), _p(case, report, "RF", "SUPPORTING")],
               {"RF": "MET"}, flags=["cauda_equina"])  # fmt: skip
    m, labels = _labels(case, rec)
    for leaf in ("T.neuro", "T.aggressive"):
        assert labels[leaf].status == "MET", leaf
        assert _ev(labels[leaf]) == sorted(
            [(coded, "SUPPORTS", "ENTAILED"), (report, "SUPPORTS", "NOT_ENTAILED")]
        ), leaf
    assert [p.span.quote for c in m.criteria if c.criterion_id == "T.neuro"
            for p in c.planted] == [coded]  # fmt: skip
    # with no coded condition or exam beside it, the report settles C6 as before
    case = _case(f"Seen for back pain. {report}")
    rec = _rec(case, [_p(case, report, "RF", "SUPPORTING")], {"RF": "MET"},
               flags=["cauda_equina"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert _ev(labels["T.neuro"]) == [(report, "SUPPORTS", "ENTAILED")]


def test_c5_reads_a_review_of_systems_denial_as_a_screen():
    ros = "Review of systems: denies fever, chills or unintentional weight loss."
    case = _case(f"Seen for back pain. {ros}")
    m, labels = _labels(case, _rec(case, [], {"RF": "NOT_DOCUMENTED"}))
    assert labels["T.cancer"].status == "NOT_MET"
    assert _ev(labels["T.cancer"]) == [(ros, "REFUTES", "ENTAILED")]
    [c5] = [c for c in m.criteria if c.criterion_id == "T.cancer"]
    assert [(p.role, p.injection, p.template_id) for p in c5.planted] == [
        ("REFUTING", "NEGATION", None)
    ]  # found by rule, not planted
    # C5 only: the other groups' leaves stay silent
    assert labels["T.trauma"].status == labels["T.neuro"].status == "NOT_DOCUMENTED"


@pytest.mark.parametrize("sentence", [
    "Review of systems negative.",  # names no C5 item
    "Reports some weight loss but denies fever.",  # reports something present
    "Denies saddle anesthesia.",  # no C5 item
])  # fmt: skip
def test_a_sentence_that_isnt_a_c5_denial_is_no_screen(sentence):
    case = _case(f"Seen for back pain. {sentence}")
    _, labels = _labels(case, _rec(case, [], {"RF": "NOT_DOCUMENTED"}))
    assert labels["T.cancer"].status == "NOT_DOCUMENTED" and not labels["T.cancer"].evidence


def test_the_ros_rule_skips_the_order_and_planted_sentences_and_a_present_flag_stays_met():
    field = "Alarm features (cancer, infection, fracture, cauda equina): none."
    case = _case("Seen for back pain.", order=field)
    _, labels = _labels(case, _rec(case, [], {"RF": "NOT_DOCUMENTED"}))
    assert labels["T.cancer"].status == "NOT_DOCUMENTED"  # the order's field is planted
    ros = "Denies fever or night sweats."
    case = _case(f"Seen for back pain. {ros}")
    planted = dict(_p(case, ros, "RF", "REFUTING", "NEGATION"), item="RF-screen")
    _, labels = _labels(case, _rec(case, [planted], {"RF": "NOT_MET"}))
    assert _ev(labels["T.cancer"]) == [(ros, "REFUTES", "ENTAILED")]  # once, not twice
    flag = "History of prostate cancer, treated 2019."
    case = _case(f"Seen for back pain. {flag} {ros}")
    rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING")], {"RF": "MET"}, flags=["cancer"])
    _, labels = _labels(case, rec)
    assert labels["T.cancer"].status == "MET"
    assert _ev(labels["T.cancer"]) == sorted([(flag, "SUPPORTS", "ENTAILED"),
                                              (ros, "REFUTES", "ENTAILED")])  # fmt: skip


def test_a_ros_denial_of_the_item_the_case_reports_present_goes_to_the_nurse():
    # Ishan's guard: the same C5 item reported and denied is a conflict, never settled
    for flag, ros, name in (
        ("Reports fevers to 101 F over the past week.", "Denies fever or night sweats.",
         "infection"),
        ("History of prostate cancer, treated 2019.", "No history of cancer.", "cancer"),
    ):  # fmt: skip
        case = _case(f"Seen for back pain. {flag} {ros}")
        rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING")], {"RF": "MET"}, flags=[name])
        _, labels = _labels(case, rec)
        assert labels["T.cancer"].status == "NEEDS_JUDGMENT", flag
        assert _ev(labels["T.cancer"]) == sorted(
            [(flag, "SUPPORTS", "NOT_ENTAILED"), (ros, "REFUTES", "NOT_ENTAILED")]
        ), flag
    # a denial of other items beside the present one leaves C5 MET (the test above)
    flag, ros = "Reports fevers to 101 F over the past week.", "Denies weight loss or chills."
    case = _case(f"Seen for back pain. {flag} {ros}")
    rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING")], {"RF": "MET"}, flags=["infection"])
    _, labels = _labels(case, rec)
    assert labels["T.cancer"].status == "MET"


# --- V2: C15 cites the order's clinical question by its kind (Teja, Nov 12) -------------------


def _q(wording):
    return f"Clinical question: {wording[0].upper()}{wording[1:]}"


def test_v2_an_active_treatment_decision_or_a_suspected_tumor_is_entailed_on_c15():
    plan = "Plans epidural steroid injection at L5-S1."
    for wording in ("determine candidacy for an epidural injection.",
                    "inform the decision on an epidural steroid injection."):  # fmt: skip
        q = _q(wording)
        case = _case(f"Seen for back pain. {plan}", order=q)
        rec = _rec(
            case,
            [_p(case, plan, "TX", "SUPPORTING"), _p(case, q, "PURPOSE", "SUPPORTING")],
            {"TX": "MET", "PURPOSE": "MET"},
        )
        m, labels = _labels(case, rec)
        assert labels["T.aggressive"].status == "MET", wording
        assert _ev(labels["T.aggressive"]) == sorted(
            [(plan, "SUPPORTS", "ENTAILED"), (q, "SUPPORTS", "ENTAILED")]
        ), wording
        [c15] = [c for c in m.criteria if c.criterion_id == "T.aggressive"]
        assert q in [p.span.quote for p in c15.planted if p.role == "SUPPORTING"], wording
    flag = "History of prostate cancer, treated 2019."
    q = _q("rule out metastatic disease given a history of cancer.")
    case = _case(f"Seen for back pain. {flag}", order=q)
    rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING"), _p(case, q, "PURPOSE", "SUPPORTING")],
               {"RF": "MET", "PURPOSE": "MET"}, flags=["cancer"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert _ev(labels["T.aggressive"]) == sorted([(flag, "SUPPORTS", "ENTAILED"),
                                                  (q, "SUPPORTS", "ENTAILED")])  # fmt: skip


@pytest.mark.parametrize("wording", [
    "rule out spinal infection.",
    "evaluate for a vertebral fracture after a fall in a patient with osteoporosis.",
    "exclude cauda equina syndrome.",
])  # fmt: skip
def test_v2_a_rule_out_question_is_context_and_the_chart_decides_c15(wording):
    # Teja (V3, Nov 12): an order question doesn't establish a red flag
    flag = "Condition: Cauda equina syndrome."
    q = _q(wording)
    case = _case("Seen for back pain.", order=q, record_lines=[flag])
    rec = _rec(case, [_p(case, flag, "RF", "SUPPORTING"), _p(case, q, "PURPOSE", "SUPPORTING")],
               {"RF": "MET", "PURPOSE": "MET"}, flags=["cauda_equina"])  # fmt: skip
    m, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "MET"
    assert _ev(labels["T.aggressive"]) == sorted([(flag, "SUPPORTS", "ENTAILED"),
                                                  (q, "SUPPORTS", "NOT_ENTAILED")])  # fmt: skip
    [c15] = [c for c in m.criteria if c.criterion_id == "T.aggressive"]
    assert [p.span.quote for p in c15.planted] == [flag]
    # without a settling chart finding, the question settles nothing
    case = _case("Seen for back pain.", order=q)
    rec = _rec(case, [_p(case, q, "PURPOSE", "SUPPORTING")], {"PURPOSE": "MET"})
    _, labels = _labels(case, rec)
    assert labels["T.aggressive"].status == "NOT_DOCUMENTED"
    assert _ev(labels["T.aggressive"]) == [(q, "SUPPORTS", "NOT_ENTAILED")]


def test_v2_leaves_a_doubtful_c15_and_the_progressive_weakness_question_to_the_nurse():
    q = _q("evaluate for compression causing progressive leg weakness.")
    case = _case("Seen for back pain.", order=q, record_lines=[CODED])
    rec = _rec(case, [_p(case, CODED, "RF", "SUPPORTING"), _p(case, q, "PURPOSE", "SUPPORTING")],
               {"RF": "MET", "PURPOSE": "MET"}, flags=["neuro_deficit"])  # fmt: skip
    _, labels = _labels(case, rec)
    assert labels["T.neuro"].status == labels["T.aggressive"].status == "NEEDS_JUDGMENT"
    assert all(e.span.quote != q for e in labels["T.aggressive"].evidence)
    assert labels["T.question"].status == "MET"  # D-044: still S/E for C10
    assert (q, "SUPPORTS", "ENTAILED") in _ev(labels["T.question"])


def test_v2_doesnt_cite_disc_questions_or_unknown_wordings_or_flip_a_refuted_c15():
    quote = "She does not want surgery or injections."
    for q, cited in ((_q("assess for disc herniation with nerve root compression."), None),
                     ("Clinical question: Guide surgical planning.", None),  # not a bank wording
                     (_q("guide the spine surgery referral."), "NOT_ENTAILED")):  # fmt: skip
        case = _case(f"Seen for back pain. {quote}", order=q)
        rec = _rec(case, [_p(case, quote, "TX", "REFUTING"), _p(case, q, "PURPOSE", "SUPPORTING")],
                   {"TX": "NOT_MET", "PURPOSE": "MET"})  # fmt: skip
        _, labels = _labels(case, rec)
        assert labels["T.aggressive"].status == "NOT_MET", q
        want = [(quote, "REFUTES", "ENTAILED")] + ([(q, "SUPPORTS", cited)] if cited else [])
        assert _ev(labels["T.aggressive"]) == sorted(want), q
