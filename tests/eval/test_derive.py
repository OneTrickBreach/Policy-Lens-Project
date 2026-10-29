"""Gold case outcomes come from criterion labels and the tree, never from a case label."""

from datetime import date

import pytest

from policylens.eval.derive import derive_outcomes, gold_statuses, resolve
from policylens.schemas import CriterionType, GoldLabel
from tests.fixtures import pipeline as fx


def label(case_id, criterion_id, status, annotator="a", adjudicator=None):
    return GoldLabel(case_id=case_id, criterion_id=criterion_id, status=status, evidence=[],
                     annotator=annotator, labeled_on=date(2026, 10, 28),
                     adjudicated=adjudicator is not None, adjudicator=adjudicator)  # fmt: skip


def test_the_fixture_cases_derive_the_outcomes_they_were_written_for():
    assert derive_outcomes(fx.TREE, fx.gold()) == {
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


def test_two_adjudicated_labels_for_one_criterion_are_an_error():
    twice = [label("c", "C1", "MET", adjudicator="x"), label("c", "C1", "NOT_MET", adjudicator="y")]
    with pytest.raises(ValueError, match="2 adjudicated"):
        resolve(twice)


def test_a_judgment_leaf_never_makes_a_case_auto_approvable():
    root = fx.TREE.root
    red = root.children[0].model_copy(update={"type": CriterionType.JUDGMENT})
    tree = fx.TREE.model_copy(
        update={"root": root.model_copy(update={"children": [red, root.children[1]]})}
    )
    labels = [label("c", fx.RED, "MET"), label("c", fx.CONSERVATIVE, "NOT_DOCUMENTED"),
              label("c", fx.RADICULAR, "NOT_DOCUMENTED")]  # fmt: skip
    assert gold_statuses(tree, labels)["c"][fx.RED] == "NEEDS_JUDGMENT"
    assert derive_outcomes(tree, labels)["c"] == "INSUFFICIENT_DOCUMENTATION"


def test_a_missing_or_unknown_criterion_is_an_error():
    with pytest.raises(ValueError, match="no gold label"):
        derive_outcomes(fx.TREE, [label("c", fx.RED, "MET")])
    with pytest.raises(ValueError, match="isn't a leaf"):
        derive_outcomes(fx.TREE, [label("c", "C2.no_red_flag_path", "MET")])
