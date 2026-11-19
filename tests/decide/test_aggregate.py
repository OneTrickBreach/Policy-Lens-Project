"""The §5 rules, version 0: leaf status from evidence, the tree walk, the outcome."""

import pytest

from policylens import decide
from policylens.schemas import Criterion, CriterionResult, CriterionType
from tests.schemas.factories import decision, evidence, leaf, policy_span, tree

RED, PT = "C1.red_flag", "C2.conservative"


def node(op, *children, cid="C0.root", quote="Imaging is indicated"):
    return Criterion(id=cid, text=quote, policy_source=policy_span(quote), operator=op,
                     type=None, claim=None, children=list(children))  # fmt: skip


def results_of(status):
    """One valid result per leaf: MET and NOT_MET carry the qualifying span they need."""
    spans = {"MET": "SUPPORTS", "NOT_MET": "REFUTES"}
    return [
        CriterionResult(
            criterion_id=cid,
            status=s,
            evidence=[evidence(cid, spans[s])] if s in spans else [],
        )
        for cid, s in status.items()
    ]


def outcome(t, status, red_flags=()):
    return decide.outcome(t, results_of(status), red_flags=red_flags)


def and_tree():
    return tree(root=node("AND", leaf(RED, "red flags"), leaf(PT, "at least four weeks")))


@pytest.mark.parametrize(
    ("ev", "expected"),
    [
        ([evidence(PT, "SUPPORTS")], "MET"),
        ([evidence(PT, "REFUTES")], "NOT_MET"),
        ([evidence(PT, "SUPPORTS"), evidence(PT, "REFUTES")], "NEEDS_JUDGMENT"),
        ([], "NOT_DOCUMENTED"),
        # A near-miss stage 2 rejected: the chart says something, so a person looks (v0 reading
        # of the section 5 vs 7.3 conflict; NOT_DOCUMENTED would fail the schema).
        ([evidence(PT, "SUPPORTS", verdict="NOT_ENTAILED")], "NEEDS_JUDGMENT"),
        ([evidence(PT, "REFUTES", verdict="CONTRADICTED")], "NEEDS_JUDGMENT"),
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
    assert outcome(tree(), {RED: "NOT_DOCUMENTED", PT: "MET"}) == ("AUTO_APPROVE", [])


def test_and_with_a_missing_leaf_asks_for_that_records():
    t = and_tree()
    assert outcome(t, {RED: "MET", PT: "NOT_DOCUMENTED"}) == (
        "INSUFFICIENT_DOCUMENTATION",
        [PT],
    )


@pytest.mark.parametrize("blocker", ["NOT_MET", "NEEDS_JUDGMENT"])
def test_a_blocked_path_escalates_never_denies(blocker):
    assert outcome(and_tree(), {RED: "MET", PT: blocker}) == ("ESCALATE", [])
    assert outcome(tree(), {RED: blocker, PT: blocker})[0] == "ESCALATE"


def test_missing_records_beat_a_blocked_alternative():
    # OR: one path blocked by NOT_MET, the other only missing records → ask for the records.
    assert outcome(tree(), {RED: "NOT_MET", PT: "NOT_DOCUMENTED"}) == (
        "INSUFFICIENT_DOCUMENTATION",
        [PT],
    )


def test_the_request_follows_the_trees_order_not_the_fewest_missing_leaves():
    # Track A's decision 5 (D-054, Nov 17 review): under an OR, the first open child is asked
    # for, so a chart silent on both paths asks for the first path's records even when the
    # second would need fewer.
    a, b, c = (
        leaf("C1.a", "red flags"),
        leaf("C2.b", "at least four weeks"),
        leaf("C3.c", "reasonable trial"),
    )
    inner = node("AND", a, b, cid="C4.and", quote="conservative management")
    t = tree(root=node("OR", inner, c))
    status = {"C1.a": "NOT_DOCUMENTED", "C2.b": "NOT_DOCUMENTED", "C3.c": "NOT_DOCUMENTED"}
    assert outcome(t, status) == ("INSUFFICIENT_DOCUMENTATION", ["C1.a", "C2.b"])
    status["C1.a"] = "MET"
    assert outcome(t, status) == ("INSUFFICIENT_DOCUMENTATION", ["C2.b"])
    status["C1.a"] = "NOT_MET"  # the first path is blocked: the next open one is asked for
    assert outcome(t, status) == ("INSUFFICIENT_DOCUMENTATION", ["C3.c"])
    status["C1.a"], status["C3.c"] = "NOT_DOCUMENTED", "MET"  # a path that holds needs nothing
    assert outcome(t, status)[0] == "AUTO_APPROVE"


def test_every_leaf_needs_a_status():
    with pytest.raises(ValueError, match="no result"):
        outcome(tree(), {PT: "MET"})


def test_the_tree_hash_is_stable_and_tracks_content():
    assert decide.tree_sha256(tree()) == decide.tree_sha256(tree())
    assert decide.tree_sha256(tree()) != decide.tree_sha256(tree(tree_version="v2"))


# ---- Found by the independent review (Oct 28) ---------------------------------------------


def test_a_met_criterion_with_a_rejected_near_miss_escalates_instead_of_crashing():
    # Stage 2 accepted one span and rejected a near-miss beside it. The criterion is MET, but
    # rule 1 needs every SUPPORTS span on it to pass both stages, and so does the schema.
    mixed = CriterionResult(
        criterion_id=PT,
        status="MET",
        evidence=[evidence(PT, "SUPPORTS"), evidence(PT, "SUPPORTS", verdict="NOT_ENTAILED")],
    )
    red = CriterionResult(criterion_id=RED, status="NOT_DOCUMENTED", evidence=[])
    result, missing = decide.outcome(tree(), [red, mixed], red_flags=[RED])
    assert (result, missing) == ("ESCALATE", [])
    decision(result, results=[red, mixed])  # a valid Decision, not a ValidationError


# ---- Rule 3 (D-021): implemented in Phase 2 after the second review -------------------------


def test_an_uncertain_red_flag_escalates_rather_than_asking_for_records():
    status = {RED: "NEEDS_JUDGMENT", PT: "NOT_DOCUMENTED"}
    assert outcome(tree(), status, red_flags=[RED]) == ("ESCALATE", [])
    # The same statuses with no red flag declared really are a records request (rule 4).
    assert outcome(tree(), status, red_flags=[])[0] == "INSUFFICIENT_DOCUMENTATION"


def test_a_clear_red_flag_still_approves_and_a_refuted_one_still_asks_for_records():
    assert outcome(tree(), {RED: "MET", PT: "NOT_DOCUMENTED"}, red_flags=[RED])[0] == (
        "AUTO_APPROVE"
    )
    assert outcome(tree(), {RED: "NOT_MET", PT: "NOT_DOCUMENTED"}, red_flags=[RED]) == (
        "INSUFFICIENT_DOCUMENTATION",
        [PT],
    )


def test_rule_3_only_applies_after_rule_1():
    # The other path approves: a doubtful red flag doesn't stop an approval it isn't needed for.
    assert outcome(tree(), {RED: "NEEDS_JUDGMENT", PT: "MET"}, red_flags=[RED])[0] == (
        "AUTO_APPROVE"
    )


def test_red_flags_must_be_leaves_of_the_tree():
    with pytest.raises(ValueError, match="aren't leaves"):
        outcome(tree(), {RED: "MET", PT: "MET"}, red_flags=["C9.not_here"])
    with pytest.raises(ValueError, match="aren't leaves"):
        outcome(tree(), {RED: "MET", PT: "MET"}, red_flags=["C0.root"])


def test_the_red_flags_argument_cannot_be_forgotten():
    with pytest.raises(TypeError):
        decide.outcome(tree(), results_of({RED: "MET", PT: "MET"}))  # no red_flags=


def test_satisfying_leaves_is_the_path_when_one_holds_and_every_leaf_otherwise():
    a, b, c = (
        leaf("C1.a", "red flags"),
        leaf("C2.b", "at least four weeks"),
        leaf("C3.c", "reasonable trial"),
    )
    inner = node("OR", a, b, cid="C4.or", quote="conservative management")
    t = tree(root=node("AND", inner, c))
    none = {"C1.a": "NOT_DOCUMENTED", "C2.b": "NOT_DOCUMENTED", "C3.c": "NOT_DOCUMENTED"}
    assert decide.satisfying_leaves(t.root, none) == ["C1.a", "C2.b", "C3.c"]
    held = {"C1.a": "NOT_MET", "C2.b": "MET", "C3.c": "MET"}
    assert decide.satisfying_leaves(t.root, held) == ["C2.b", "C3.c"]
