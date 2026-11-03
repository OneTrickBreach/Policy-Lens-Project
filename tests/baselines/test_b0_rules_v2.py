"""B0's rules v2 for criteria tree v1 (`policylens/baselines/rules/b0_rules.v2.json`).

v2 follows Track A's Nov 2 rubric calls on C2 and C10, and reads a recent onset date (D-043).
Each example is hand-written in the shape of a line the cases carry. None is copied from a
case.
"""

import json
from pathlib import Path

import pytest

from policylens.baselines.b0_keywords import decide_case, load_rules
from policylens.decide.aggregate import ALWAYS_ESCALATE
from policylens.schemas import CriteriaTree, Document
from tests.verify.test_span import doc_of, make_case

ROOT = Path(__file__).resolve().parents[2]
RULES = load_rules(ROOT / "policylens/baselines/rules/b0_rules.v2.json")
V1 = load_rules(ROOT / "policylens/baselines/rules/b0_rules.v1.json")
TREE = CriteriaTree.model_validate_json(
    (ROOT / "data/criteria/criteria_tree.v1.json").read_text(encoding="utf-8")
)
RED_FLAGS = json.loads((ROOT / "data/criteria/red_flags.v1.json").read_text(encoding="utf-8"))[
    "red_flags"
]
C2, C10 = "C2.conservative_mgmt", "C10.treatment_change"


def status(leaf, *docs, rules=RULES):
    docs = [doc_of(d) if isinstance(d, str) else d for d in docs]
    d = decide_case(make_case(*docs), TREE, rules, red_flags=RED_FLAGS, commit="abc1234")
    return next(r.status for r in d.criterion_results if r.criterion_id == leaf)


def condition(name: str, onset: str) -> Document:
    text = f"Condition: {name} (SNOMED 0).\nOnset: {onset}.\nStatus: active."
    return Document.build(kind="fhir_resource", owner_id=f"Condition/{name}", text=text,
                          source="ehr", case_id="case-0001",
                          renderer_version="fhir-text-v1")  # fmt: skip


def test_only_c2_and_c10_changed_from_v1():
    assert set(RULES.rules) == set(V1.rules)
    assert set(RULES.rules) == {
        leaf.id for leaf in TREE.leaves() if leaf.type not in ALWAYS_ESCALATE
    }
    assert [c for c in RULES.rules if RULES.rules[c] != V1.rules[c]] == [C2, C10]


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        # Call 3: four weeks of care and symptoms still present, in one quote.
        ("The patient completed six weeks of physical therapy without clinical improvement.",
         "MET"),
        ("She finished a five-week course of physiotherapy with partial relief but persistent "
         "pain.", "MET"),
        ("He completed eight weeks of physical therapy; the pain eased briefly, then returned.",
         "MET"),
        ("He has completed 6 weeks of therapy with some improvement, though pain persists.",
         "MET"),
        # A care line alone, or a completed course alone, no longer settles C2.
        ("PT for sciatica: 12 sessions, Mar 1 to Apr 12, 2026, 6 weeks", "NOT_DOCUMENTED"),
        ("Patient completed six weeks of physical therapy.", "NOT_DOCUMENTED"),
        # Care shorter than four weeks says nothing (Track A, Nov 2): NOT_DOCUMENTED.
        ("PT for sciatica: 3 sessions, Mar 1 to Mar 8, 2026, 1 week", "NOT_DOCUMENTED"),
        ("Two weeks of physical therapy without improvement.", "NOT_DOCUMENTED"),
        ("Naproxen and physiotherapy were started today.", "NOT_DOCUMENTED"),
        # Exactly four weeks is enough.
        ("Four weeks of physical therapy without improvement.", "MET"),
        # A denial of care still refutes.
        ("He denies any physical therapy for this episode.", "NOT_MET"),
    ],
)  # fmt: skip
def test_c2_needs_four_weeks_of_care_and_persisting_symptoms_in_one_sentence(note, expected):
    assert status(C2, note) == expected


@pytest.mark.parametrize(
    ("onset", "expected"),
    [("2026-09-10", "NOT_MET"), ("2026-09-02", "NOT_DOCUMENTED"), ("2026-03-01", "NOT_DOCUMENTED")],
)
def test_c2_reads_an_episode_onset_under_four_weeks_before_the_request(onset, expected):
    # The fixtures' request date is 2026-09-30: 20 days, exactly 28, and seven months.
    assert status(C2, condition("Low back pain", onset)) == expected
    assert status(C2, condition("Influenza", "2026-09-10")) == "NOT_DOCUMENTED"


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        # Call 1: a treatment decision, or a suspected diagnosis to confirm or rule out.
        ("Question for radiology: Evaluate for a herniated disc compressing a nerve root.", "MET"),
        ("Clinical question: Guide the target level for a spinal injection.", "MET"),
        ("Question to be answered: Inform the decision on referral for spine surgery.", "MET"),
        ("Clinical question: Rule out cauda equina compression.", "MET"),
        ("Question for radiology: Exclude metastatic disease of the spine.", "MET"),
        ("MRI requested to assess for a disc herniation causing radiculopathy.", "MET"),
        ("MRI requested to plan surgery: findings will guide the spine surgery referral.", "MET"),
        # Track A's Nov 2 correction (D-044): the cause of a red-flag finding the question names.
        ("Question for radiology: Assess the cause of new motor weakness in the leg.", "MET"),
        ("MRI requested to evaluate the cause of progressive neurological deficits.", "MET"),
        ("Clinical question: Assess the cause of new saddle numbness.", "MET"),
        # D-044's findings are C5's and C6's items, night pain and weight loss among them.
        ("Clinical question: Evaluate the cause of night pain and weight loss.", "MET"),
        ("Reason for exam: find the cause of progressive weakness in the right leg.", "MET"),
        # Rubric v1 counts only saddle or perineal numbness as a red-flag finding.
        ("Clinical question: Assess the cause of numbness in the left foot.", "NOT_DOCUMENTED"),
        ("Reason for exam: find the cause of the patient's sciatica.", "NOT_DOCUMENTED"),
        # Characterizing a known diagnosis, or naming none, says nothing.
        ("Clinical question: Characterize degenerative disc disease of the lumbar spine.",
         "NOT_DOCUMENTED"),
        ("Question for radiology: Assess the extent of degenerative disc disease.",
         "NOT_DOCUMENTED"),
        ("MRI requested to assess the extent of degenerative disc disease.", "NOT_DOCUMENTED"),
        # The presenting complaint alone stays NOT_DOCUMENTED.
        ("Clinical question: Assess the cause of the low back pain.", "NOT_DOCUMENTED"),
        ("Clinical question: Evaluate low back pain.", "NOT_DOCUMENTED"),
        ("MRI requested today for further evaluation.", "NOT_DOCUMENTED"),
    ],
)  # fmt: skip
def test_c10_needs_a_named_decision_or_suspected_diagnosis(note, expected):
    assert status(C10, note) == expected
    if expected == "NOT_DOCUMENTED" and "question" in note.lower():
        assert status(C10, note, rules=V1) == "MET"  # v1 counted any question line
