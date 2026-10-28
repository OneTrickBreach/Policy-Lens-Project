"""Criterion and CriteriaTree shape rules (PLAN.md §7.3)."""

from datetime import date

import pytest
from pydantic import ValidationError

from policylens.schemas import Criterion, CriterionType, NodeSignoff
from tests.schemas.factories import leaf, policy_span, tree


def test_the_factory_tree_is_valid():
    t = tree()
    assert [n.id for n in t.nodes()] == ["C0.root", "C1.red_flag", "C2.conservative"]
    assert [n.id for n in t.leaves()] == ["C1.red_flag", "C2.conservative"]
    assert t.node("C2.conservative").type is CriterionType.TEMPORAL


def test_a_leaf_needs_a_type_and_a_claim_and_no_children():
    span = policy_span("red flags")
    base = dict(id="L", text="red flags", policy_source=span, operator="LEAF")
    with pytest.raises(ValidationError):
        Criterion(**base, type=None, claim="x")
    with pytest.raises(ValidationError):
        Criterion(**base, type=CriterionType.OBJECTIVE, claim=None)
    with pytest.raises(ValidationError):
        Criterion(
            **base, type=CriterionType.OBJECTIVE, claim="x", children=[leaf("A", "red flags")]
        )


def test_and_or_need_two_children_and_no_type_or_claim():
    span = policy_span("red flags")
    one = [leaf("A", "red flags")]
    two = [leaf("A", "red flags"), leaf("B", "red flags")]
    base = dict(id="N", text="red flags", policy_source=span, operator="AND")
    with pytest.raises(ValidationError):
        Criterion(**base, type=None, claim=None, children=one)
    with pytest.raises(ValidationError):
        Criterion(**base, type=CriterionType.OBJECTIVE, claim=None, children=two)
    with pytest.raises(ValidationError):
        Criterion(**base, type=None, claim="x", children=two)
    assert Criterion(**base, type=None, claim=None, children=two).operator == "AND"


def test_ids_are_unique_across_the_tree():
    t = tree().model_dump()
    t["root"]["children"][1]["id"] = "C1.red_flag"
    with pytest.raises(ValidationError, match="unique"):
        type(tree()).model_validate(t)


def test_policy_sources_point_at_the_policy_document():
    t = tree().model_dump()
    t["root"]["children"][0]["policy_source"]["document_id"] = "policy:other:000000000000"
    with pytest.raises(ValidationError, match="policy document"):
        type(tree()).model_validate(t)


def test_signoffs_must_name_real_nodes_once():
    so = NodeSignoff(criterion_id="C1.red_flag", verified_by="reviewer-a", verified_on=date.today())
    with pytest.raises(ValidationError):
        tree(signoffs=[so.model_copy(update={"criterion_id": "C9.missing"})])
    with pytest.raises(ValidationError):
        tree(signoffs=[so, so])


def test_signed_off_only_when_every_node_is():
    ids = [n.id for n in tree().nodes()]
    signoffs = [NodeSignoff(criterion_id=i, verified_by="r", verified_on=date.today()) for i in ids]
    assert not tree(signoffs=signoffs[:-1]).is_signed_off()
    assert tree(signoffs=signoffs).is_signed_off()


def test_tree_version_and_policy_are_pinned():
    with pytest.raises(ValidationError):
        tree(tree_version="1")
    with pytest.raises(ValidationError):
        tree(policy_id="Aetna CPB 0236")


def test_tree_round_trips_through_json():
    t = tree()
    assert type(t).model_validate_json(t.model_dump_json()) == t
