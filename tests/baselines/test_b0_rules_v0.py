"""B0's rules for criteria tree v0 (`policylens/baselines/rules/b0_rules.v0.json`).

Each example is hand-written in the shape of a line the cases carry: a note sentence, or a
rendered record or order line. None is copied from a case.
"""

import json
from pathlib import Path

import pytest

from policylens.baselines.b0_keywords import decide_case, load_rules
from policylens.decide.aggregate import ALWAYS_ESCALATE
from policylens.schemas import CriteriaTree
from tests.verify.test_span import doc_of, make_case

ROOT = Path(__file__).resolve().parents[2]
RULES = load_rules(ROOT / "policylens/baselines/rules/b0_rules.v0.json")
TREE = CriteriaTree.model_validate_json(
    (ROOT / "data/criteria/criteria_tree.v0.json").read_text(encoding="utf-8")
)
RED_FLAGS = json.loads((ROOT / "data/criteria/red_flags.v0.json").read_text(encoding="utf-8"))[
    "red_flags"
]


def statuses(*notes):
    d = decide_case(make_case(*(doc_of(n) for n in notes)), TREE, RULES, red_flags=RED_FLAGS,
                    commit="abc1234")  # fmt: skip
    return {r.criterion_id: r.status for r in d.criterion_results}


def test_the_rules_cover_every_automatable_leaf_of_tree_v0_and_nothing_else():
    assert RULES.tree_version == TREE.tree_version
    automatable = {leaf.id for leaf in TREE.leaves() if leaf.type not in ALWAYS_ESCALATE}
    assert set(RULES.rules) == automatable


@pytest.mark.parametrize(
    ("note", "leaf", "expected"),
    [
        ("Patient completed six weeks of physical therapy.", "C2", "MET"),
        ("PT for sciatica: 12 sessions, Mar 1 to Apr 12, 2026, 6 weeks", "C2", "MET"),
        ("PT for sciatica: 3 sessions, Mar 1 to Mar 8, 2026, 1 week", "C2", "NM"),
        ("Naproxen and physical therapy were started today.", "C2", "NM"),
        ("Back pain that began today.", "C2", "ND"),
        ("She will be referred to a spine surgeon after the MRI.", "C15", "MET"),
        ("He declines surgery and steroid injections.", "C15", "NM"),
        ("Red-flag screen: none identified on history and exam.", "C6", "NM"),
        ("Red flags: none.", "C5", "NM"),
        ("She reports new urinary retention.", "C6", "MET"),
        # A partial denial settles nothing (Track B's silver rule red_flag_group).
        ("He denies fever, chills, or bowel or bladder dysfunction.", "C5", "ND"),
        ("He denies fever, chills, or bowel or bladder dysfunction.", "C6", "ND"),
        ("Condition: Benign neoplasm of skin (SNOMED 0).", "C5", "ND"),
        ("History of malignant neoplasm of the breast.", "C5", "MET"),
        ("Electronically signed by the ordering physician on 2026-05-01.", "C8", "MET"),
        ("Order signature pending.", "C8", "NM"),
        ("Exam shows tenderness over the lumbar paraspinal muscles.", "C9", "MET"),
        ("Clinical question: Evaluate for a herniated disc.", "C10", "MET"),
        ("Prior lumbar imaging: none.", "C12", "MET"),
        ("Prior lumbar imaging: MRI lumbar spine, May 2024.", "C12", "NM"),
    ],
)  # fmt: skip
def test_each_leaf_reads_the_lines_it_was_written_for(note, leaf, expected):
    [cid] = [c for c in RULES.rules if c.split(".")[0] == leaf]
    assert statuses(note)[cid] == {"ND": "NOT_DOCUMENTED", "NM": "NOT_MET"}.get(expected, expected)
