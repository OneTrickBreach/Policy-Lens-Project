"""The §5 rules, version 0: leaf status from evidence, the tree walk, the outcome."""

import pytest

from policylens import decide
from policylens.schemas import Criterion, CriterionType
from tests.schemas.factories import evidence, leaf, policy_span, tree

RED, PT = "C1.red_flag", "C2.conservative"


def node(op, *children, cid="C0.root", quote="Imaging is indicated"):
    return Criterion(id=cid, text=quote, policy_source=policy_span(quote), operator=op,
                     type=None, claim=None, children=list(children))  # fmt: skip


def and_tree():
    return tree(root=node("AND", leaf(RED, "red flags"), leaf(PT, "at least four weeks")))


@pytest.mark.parametrize(
    ("ev", "expected"),
    [
        ([evidence(PT, "SUPPORTS")], "MET"),
        ([evidence(PT, "REFUTES")], "NOT_MET"),
        ([evidence(PT, "SUPPORTS"), evidence(PT, "REFUTES")], "NEEDS_JUDGMENT"),
        ([], "NOT_DOCUMENTED"),
        ([evidence(PT, "SUPPORTS", verdict="NOT_ENTAILED")], "NOT_DOCUMENTED"),  # a near-miss
        ([evidence(PT, "SUPPORTS", verified=False, verdict="UNCHECKED")], "NOT_DOCUMENTED"),
        ([evidence(PT, "SUPPORTS"), evidence(PT, "REFUTES", verdict="CONTRADICTED")], "MET"),
    ],
)
def test_leaf_status_follows_section_5(ev, expected):
    assert decide.leaf_status(leaf(PT, "at least four weeks"), ev) == expected


@pytest.mark.parametrize("ctype", [CriterionType.JUDGMENT, CriterionType.UNRESOLVABLE])
def test_judgment_and_unresolvable_leaves_always_need_judgment(ctype):
    assert decide.leaf_status(leaf(PT, "reasonable trial", ctype), [evidence(PT)]) == (
        "NEEDS_JUDGMENT"
    )


def test_or_approves_on_any_met_child():
    assert decide.outcome(tree(), {RED: "NOT_DOCUMENTED", PT: "MET"}) == ("AUTO_APPROVE", [])


def test_and_with_a_missing_leaf_asks_for_that_records():
    t = and_tree()
    assert decide.outcome(t, {RED: "MET", PT: "NOT_DOCUMENTED"}) == (
        "INSUFFICIENT_DOCUMENTATION",
        [PT],
    )


@pytest.mark.parametrize("blocker", ["NOT_MET", "NEEDS_JUDGMENT"])
def test_a_blocked_path_escalates_never_denies(blocker):
    assert decide.outcome(and_tree(), {RED: "MET", PT: blocker}) == ("ESCALATE", [])
    assert decide.outcome(tree(), {RED: blocker, PT: blocker})[0] == "ESCALATE"


def test_missing_records_beat_a_blocked_alternative():
    # OR: one path blocked by NOT_MET, the other only missing records → ask for the records.
    assert decide.outcome(tree(), {RED: "NOT_MET", PT: "NOT_DOCUMENTED"}) == (
        "INSUFFICIENT_DOCUMENTATION",
        [PT],
    )


def test_the_easiest_path_names_the_fewest_missing_leaves():
    a, b, c = (
        leaf("C1.a", "red flags"),
        leaf("C2.b", "at least four weeks"),
        leaf("C3.c", "reasonable trial"),
    )
    inner = node("AND", a, b, cid="C4.and", quote="conservative management")
    t = tree(root=node("OR", inner, c))
    status = {"C1.a": "NOT_DOCUMENTED", "C2.b": "NOT_DOCUMENTED", "C3.c": "NOT_DOCUMENTED"}
    assert decide.outcome(t, status) == ("INSUFFICIENT_DOCUMENTATION", ["C3.c"])
    status["C1.a"] = "MET"
    assert decide.outcome(t, status) == ("INSUFFICIENT_DOCUMENTATION", ["C2.b"])  # tie: first


def test_every_leaf_needs_a_status():
    with pytest.raises(ValueError, match="no status"):
        decide.outcome(tree(), {PT: "MET"})


def test_the_tree_hash_is_stable_and_tracks_content():
    assert decide.tree_sha256(tree()) == decide.tree_sha256(tree())
    assert decide.tree_sha256(tree()) != decide.tree_sha256(tree(tree_version="v2"))
