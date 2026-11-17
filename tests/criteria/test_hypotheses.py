"""Card F2's baseline trials: three hypothesis templates, and the steward's negations cover every
leaf of the frozen tree."""

import copy

import pytest

from policylens.criteria import hypotheses, tree
from tests.criteria.helpers import MANIFEST, POLICY, SOURCE

FIXTURE = tree.build(SOURCE, POLICY, MANIFEST)[0]
HYPOTHESES = {"tree_version": "v0", "frame": "The chart shows that ", "negations": {
    "C2.rf": "The patient has none of major trauma, fever or chills.",
    "C3.care": "The patient did not have four weeks of conservative care.",
    "C4.order": "The order is not signed.",
}}  # fmt: skip


def test_the_committed_templates_cover_the_frozen_tree():
    frozen = tree.load_tree(tree.paths("v1")[1])
    found = hypotheses.load_hypotheses("v1")
    assert hypotheses.check_hypotheses(frozen, found) == []
    for leaf in frozen.leaves():
        negation = found["negations"][leaf.id]
        assert negation != leaf.claim and negation.endswith(".")


@pytest.mark.parametrize("stance", ["SUPPORTS", "REFUTES"])
def test_the_claim_template_is_the_claim_for_either_stance(stance):
    assert hypotheses.hypothesis(FIXTURE, "C3.care", stance, "claim", HYPOTHESES) == (
        "The patient had four weeks of conservative care.")  # fmt: skip
    assert hypotheses.target_label(stance, "claim") == (
        "entailment" if stance == "SUPPORTS" else "contradiction")  # fmt: skip


def test_the_negation_template_negates_only_a_refuting_span():
    h = hypotheses.hypothesis
    assert h(FIXTURE, "C4.order", "SUPPORTS", "negation", HYPOTHESES) == "The order is signed."
    assert h(FIXTURE, "C4.order", "REFUTES", "negation", HYPOTHESES) == "The order is not signed."
    assert hypotheses.target_label("REFUTES", "negation") == "entailment"


def test_the_framed_template_reads_on_after_the_frame():
    assert hypotheses.hypothesis(FIXTURE, "C3.care", "REFUTES", "framed", HYPOTHESES) == (
        "The chart shows that the patient had four weeks of conservative care.")  # fmt: skip
    capitals = copy.deepcopy(FIXTURE)
    capitals.node("C4.order").claim = "MRI order is signed."
    assert hypotheses.hypothesis(capitals, "C4.order", "SUPPORTS", "framed", HYPOTHESES) == (
        "The chart shows that MRI order is signed.")  # fmt: skip
    assert hypotheses.target_label("REFUTES", "framed") == "contradiction"


@pytest.mark.parametrize(
    "args, message",
    [
        (("C3.care", "REFUTES", "question"), "template must be one of"),
        (("C3.care", "DOUBTS", "claim"), "stance must be one of"),
        (("C1.indication", "REFUTES", "negation"), "an OR node, not a leaf"),
    ],
)
def test_a_bad_request_raises(args, message):
    with pytest.raises(ValueError, match=message):
        hypotheses.hypothesis(FIXTURE, *args, HYPOTHESES)


def test_a_missing_negation_and_another_trees_file_are_caught():
    partial = copy.deepcopy(HYPOTHESES)
    del partial["negations"]["C4.order"]
    with pytest.raises(ValueError, match="no negation for C4.order"):
        hypotheses.hypothesis(FIXTURE, "C4.order", "REFUTES", "negation", partial)
    assert hypotheses.check_hypotheses(FIXTURE, partial) == [
        "leaves without a negation: ['C4.order']"]  # fmt: skip
    other = dict(HYPOTHESES, tree_version="v1")
    with pytest.raises(ValueError, match="for tree v1, not v0"):
        hypotheses.hypothesis(FIXTURE, "C4.order", "REFUTES", "negation", other)
