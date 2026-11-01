"""Tree v0 is the steward's list placed verbatim in the policy, and it passes stage 1."""

import copy
import json
import re

import pytest

from policylens.config import CRITERIA_DIR
from policylens.criteria import tree
from policylens.ingest import lcd, parse
from policylens.schemas import CriteriaTree
from policylens.verify.span import check_tree
from tests.criteria.helpers import MANIFEST, POLICY, SOURCE


def test_a_quote_is_placed_where_it_occurs_once():
    span = tree.place("after four weeks of conservative care", POLICY)
    assert POLICY.text[span.start_char : span.end_char] == span.quote


@pytest.mark.parametrize(
    "clause, message",
    [
        ("order", "occurs 2 times"),  # ambiguous: never placed by guesswork
        ("after six weeks", "occurs 0 times"),
        ("", "empty"),
        ({"from": "ajor trauma", "through": "Chills"}, "whole lines"),
        ({"from": "Major trauma", "through": "Chill"}, "whole lines"),
        ({"from": "Chills", "through": "Major trauma"}, "comes before"),
        ({"from": "Fever", "through": "conservative care."}, "paragraph break"),
        ({"from": "Fever"}, "is a quote or"),
    ],
)
def test_bad_clauses_are_refused(clause, message):
    with pytest.raises(ValueError, match=message):
        tree.place(clause, POLICY)


def test_a_run_of_lines():
    span = tree.place({"from": "Major trauma", "through": "Chills"}, POLICY)
    assert span.quote == "Major trauma\nFever\nChills"


def test_build_from_the_steward_list():
    t, red_flags = tree.build(SOURCE, POLICY, MANIFEST)
    assert red_flags == {"tree_version": "v0", "red_flags": ["C2.rf"]}
    assert [n.id for n in t.nodes()] == ["C0.root", "C1.indication", "C2.rf", "C3.care",
                                         "C4.order"]  # fmt: skip
    for n in t.nodes():
        assert n.text == n.policy_source.quote
    assert check_tree(t, POLICY) == {}
    assert (t.policy_version, t.retrieved_on, t.signoffs) == ("40", MANIFEST.retrieved_on, [])


def test_only_a_leaf_can_be_a_red_flag():
    src = copy.deepcopy(SOURCE)
    src["root"]["children"][0]["red_flag"] = True
    with pytest.raises(ValueError, match="only a leaf"):
        tree.build(src, POLICY, MANIFEST)


# ---- The committed v0 --------------------------------------------------------------------

SOURCE_V0 = json.loads(tree.SOURCE_PATH.read_text(encoding="utf-8"))
V0 = tree.load_tree()
RED_FLAGS_V0 = json.loads(tree.RED_FLAGS_PATH.read_text(encoding="utf-8"))
DRAFT_MD = (CRITERIA_DIR / "draft.md").read_text(encoding="utf-8")
# draft.md describes the newest list, where sign-off changes land (A7.1). v0 stays pinned by
# its committed tree and `tree --check`.
STEWARD_SOURCE = json.loads(tree.paths("v1")[0].read_text(encoding="utf-8"))


def _walk(src):
    yield src
    for child in src.get("children", []):
        yield from _walk(child)


def test_v0_is_a_valid_tree_of_8_to_10_leaves():
    assert isinstance(V0, CriteriaTree) and V0.tree_version == "v0"
    assert 8 <= len(V0.leaves()) <= 10
    assert V0.policy_id == lcd.POLICY_ID and V0.policy_version == lcd.VERSION
    for n in V0.nodes():
        assert n.text == n.policy_source.quote


def test_v0_red_flags_are_its_marked_leaves():
    marked = [s["id"] for s in _walk(SOURCE_V0["root"]) if s.get("red_flag")]
    assert {"tree_version": V0.tree_version, "red_flags": marked} == RED_FLAGS_V0
    assert set(marked) <= {leaf.id for leaf in V0.leaves()}


def test_v0_matches_its_source():
    nodes = {s["id"]: s for s in _walk(SOURCE_V0["root"])}
    assert [n.id for n in V0.nodes()] == list(nodes)
    for n in V0.leaves():
        assert (n.type.value, n.claim) == (nodes[n.id]["type"], nodes[n.id]["claim"])


def _sections(md: str) -> dict[str, str]:
    """Each node's own block of draft.md, keyed by its heading's ID."""
    blocks = re.split(r"\n### ", md.split("\n## Nodes\n", 1)[1].split("\n## ", 1)[0])
    return {b.split("\n", 1)[0].strip(): b for b in blocks[1:]}


def _parents(src, parent=None):
    yield src["id"], parent
    for child in src.get("children", []):
        yield from _parents(child, src["id"])


def test_the_source_agrees_with_the_steward_list():
    # draft.md is what the steward checked; the JSON must not drift from it, node by node:
    # operator, place in the tree, clause, type, claim and red-flag mark, each in its own block.
    sections = _sections(DRAFT_MD)
    parents = dict(_parents(STEWARD_SOURCE["root"]))
    assert list(sections) == list(parents)  # the same nodes, in the same order
    for s in _walk(STEWARD_SOURCE["root"]):
        sec = sections[s["id"]]
        assert f"**Operator:** {s['operator']}\n" in sec, s["id"]
        clause = s["clause"]
        if isinstance(clause, dict):  # the exact run, so a shortened clause can't pass
            line = f'**Verbatim clause:** from "{clause["from"]}" through "{clause["through"]}"'
        else:
            line = f'**Verbatim clause:** "{clause}"\n'
        assert line in sec, (s["id"], line)
        if s["operator"] == "LEAF":
            assert f"**Parent:** {parents[s['id']]}\n" in sec, s["id"]
            assert f"**Type:** {s['type'].upper()}\n" in sec, s["id"]
            assert f'**Claim:** "{s["claim"]}"' in sec, s["id"]
            assert f"**Red flag:** {'yes' if s['red_flag'] else 'no'}" in sec, s["id"]
        else:
            kids = ", ".join(c["id"] for c in s["children"])
            assert f"**Children:** {kids}\n" in sec, s["id"]
    listed = re.search(r"## Red-flag leaves\n\n(.+)\n", DRAFT_MD).group(1)
    marked = [s["id"] for s in _walk(STEWARD_SOURCE["root"]) if s.get("red_flag")]
    assert re.findall(r"`([^`]+)`", listed) == marked


def test_v0_offsets_agree_with_each_other():
    # CI has no policy text (D-014), but a quote inside another node's quote must sit at the
    # same place in both: C12 and C13 inside C11, C2 inside C14.
    nodes = V0.nodes()
    pairs = 0
    for a in nodes:
        for b in nodes:
            inner, outer = b.policy_source, a.policy_source
            if a is b or outer.quote.count(inner.quote) != 1:
                continue
            assert inner.start_char - outer.start_char == outer.quote.index(inner.quote), (
                a.id,
                b.id,
            )
            pairs += 1
    assert pairs >= 3
    # The red-flag runs follow their header and each other: '"Red flags" include:' and a blank
    # line, then C4's lines, then C5's, then C6's, one newline apart.
    header, c4, c5, c6 = (V0.node(i).policy_source for i in
                          ("C3.red_flag", "C4.rf_trauma", "C5.rf_cancer_infection",
                           "C6.rf_neurologic"))  # fmt: skip
    assert (c4.start_char, c5.start_char, c6.start_char) == (
        header.end_char + 2,
        c4.end_char + 1,
        c5.end_char + 1,
    )


# ---- Against the real pinned page. It is git-ignored (D-014), so CI skips these. ---------

needs_page = pytest.mark.skipif(not lcd.PAGE_PATH.exists(), reason="the pinned page isn't here")


@needs_page
def test_v0_passes_stage_1_on_the_pinned_policy():
    policy = parse.load_policy()
    assert V0.policy_document_id == policy.document_id
    assert check_tree(V0, policy) == {}


@needs_page
def test_a_rebuild_is_byte_identical():
    assert tree.main(["--check"]) == 0
