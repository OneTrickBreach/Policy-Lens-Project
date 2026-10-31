"""Gold case outcomes come from criterion labels and the tree, never from a case label."""

from datetime import date

import pytest

from policylens.eval.derive import derive_outcomes, gold_statuses, resolve
from policylens.schemas import CriterionType, GoldLabel
from tests.fixtures import pipeline as fx

FLAGS = fx.RED_FLAGS


def label(case_id, criterion_id, status, annotator="a", adjudicator=None):
    return GoldLabel(case_id=case_id, criterion_id=criterion_id, status=status, evidence=[],
                     annotator=annotator, labeled_on=date(2026, 10, 28),
                     adjudicated=adjudicator is not None, adjudicator=adjudicator)  # fmt: skip


def test_the_fixture_cases_derive_the_outcomes_they_were_written_for():
    assert derive_outcomes(fx.TREE, fx.gold(), red_flags=FLAGS) == {
        "fx-01-clean": "AUTO_APPROVE",
        "fx-02-near-miss": "ESCALATE",  # conservative care NOT_MET, red flag refuted
        "fx-03-negated-red-flag": "AUTO_APPROVE",
        "fx-04-red-flag": "AUTO_APPROVE",
        "fx-05-silent": "INSUFFICIENT_DOCUMENTATION",
        "fx-06-copy-forward": "AUTO_APPROVE",
        "fx-07-contradiction": "ESCALATE",  # conservative care NEEDS_JUDGMENT
    }


def test_agreeing_annotators_resolve_and_disagreeing_ones_need_adjudication():
    same = [label("c", "C1", "MET", "a"), label("c", "C1", "MET", "b")]
    assert resolve(same)[("c", "C1")].status == "MET"
    split = [label("c", "C1", "MET", "a"), label("c", "C1", "NOT_MET", "b")]
    with pytest.raises(ValueError, match="annotators disagree"):
        resolve(split)
    settled = [*split, label("c", "C1", "NOT_MET", "a", adjudicator="the three of us")]
    assert resolve(settled)[("c", "C1")].status == "NOT_MET"


def test_agreeing_annotators_resolve_the_same_way_whatever_the_file_order():
    # Review: resolve kept whichever label came first, so recall spans depended on file order.
    a, b = label("c", "C1", "MET", "annotator-z"), label("c", "C1", "MET", "annotator-a")
    assert resolve([a, b])[("c", "C1")].annotator == "annotator-a"
    assert resolve([b, a])[("c", "C1")].annotator == "annotator-a"


def test_a_blind_annotators_label_comes_before_an_unblinded_ones():
    # D-033: an annotator who saw the manifests shouldn't define the shared cases' spans.
    a, z = label("c", "C1", "MET", "annotator-a"), label("c", "C1", "MET", "annotator-z")
    assert resolve([a, z], unblinded={"annotator-a"})[("c", "C1")].annotator == "annotator-z"
    # Alone, theirs is still the label: flagged by the runner, never dropped.
    assert resolve([a], unblinded={"annotator-a"})[("c", "C1")].annotator == "annotator-a"
    # Adjudication still wins, and a status disagreement is still an error.
    settled = [a, z, label("c", "C1", "MET", "annotator-a", adjudicator="the three of us")]
    assert resolve(settled, unblinded={"annotator-a"})[("c", "C1")].adjudicated
    with pytest.raises(ValueError, match="annotators disagree"):
        resolve([a, label("c", "C1", "NOT_MET", "annotator-z")], unblinded={"annotator-a"})


def test_two_adjudicated_labels_for_one_criterion_are_an_error():
    twice = [label("c", "C1", "MET", adjudicator="x"), label("c", "C1", "NOT_MET", adjudicator="y")]
    with pytest.raises(ValueError, match="2 adjudicated"):
        resolve(twice)


def judgment_red_flag_tree():
    root = fx.TREE.root
    red = root.children[0].model_copy(update={"type": CriterionType.JUDGMENT})
    return fx.TREE.model_copy(
        update={"root": root.model_copy(update={"children": [red, root.children[1]]})}
    )


def test_a_judgment_leaf_never_makes_a_case_auto_approvable():
    tree = judgment_red_flag_tree()
    labels = [label("c", fx.RED, "MET"), label("c", fx.CONSERVATIVE, "NOT_DOCUMENTED"),
              label("c", fx.RADICULAR, "NOT_DOCUMENTED")]  # fmt: skip
    assert gold_statuses(tree, labels)["c"][fx.RED] == "NEEDS_JUDGMENT"
    # It's the red flag, and it needs judgment: a nurse, never a records request (D-021).
    assert derive_outcomes(tree, labels, red_flags=FLAGS)["c"] == "ESCALATE"


def test_a_doubtful_red_flag_in_gold_derives_escalate():
    # Review: gold copied the system's D-021 gap, so the eval scored the violation as right.
    labels = [label("c", fx.RED, "NEEDS_JUDGMENT"), label("c", fx.CONSERVATIVE, "NOT_DOCUMENTED"),
              label("c", fx.RADICULAR, "NOT_DOCUMENTED")]  # fmt: skip
    assert derive_outcomes(fx.TREE, labels, red_flags=FLAGS)["c"] == "ESCALATE"


def test_a_missing_or_unknown_criterion_is_an_error():
    with pytest.raises(ValueError, match="no gold label"):
        derive_outcomes(fx.TREE, [label("c", fx.RED, "MET")], red_flags=FLAGS)
    with pytest.raises(ValueError, match="isn't a leaf"):
        derive_outcomes(fx.TREE, [label("c", "C2.no_red_flag_path", "MET")], red_flags=FLAGS)
