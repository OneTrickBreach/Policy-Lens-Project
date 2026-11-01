"""A8.1: JUDGMENT and UNRESOLVABLE leaves always need judgment; every other leaf has one records
request."""

import copy
import json

import pytest

from policylens import decide
from policylens.config import CRITERIA_DIR
from policylens.criteria import routing, tree, verify_cli
from policylens.schemas import MissingItem
from tests.criteria.helpers import MANIFEST, POLICY, SOURCE


def _tree(retype: dict | None = None):
    """The fixture tree (leaves C2.rf, C3.care, C4.order), with some leaves retyped."""
    src = copy.deepcopy(SOURCE)
    for node in src["root"]["children"][0]["children"] + src["root"]["children"][1:]:
        node["type"] = (retype or {}).get(node["id"], node["type"])
    return tree.build(src, POLICY, MANIFEST)[0]


REQUESTS = {"tree_version": "v0", "requests": {
    "C2.rf": "The red-flag history.",
    "C3.care": "Notes on four weeks of care.",
    "C4.order": "The signed order.",
}}  # fmt: skip


def test_each_automatable_leaf_gets_its_request():
    t = _tree()
    for cid, text in REQUESTS["requests"].items():
        assert routing.missing_item(t, cid, REQUESTS) == MissingItem(criterion_id=cid,
                                                                     description=text)  # fmt: skip


@pytest.mark.parametrize("kind", ["judgment", "unresolvable"])
def test_a_leaf_that_always_needs_judgment_never_asks_for_records(kind):
    t = _tree({"C3.care": kind})
    assert [routing.needs_judgment(leaf) for leaf in t.leaves()] == [False, True, False]
    with pytest.raises(ValueError, match=f"C3.care is {kind}: it always needs judgment"):
        routing.missing_item(t, "C3.care", REQUESTS)
    assert routing.check_requests(t, REQUESTS) == [
        "requests for leaves that always need judgment: ['C3.care']"]  # fmt: skip


@pytest.mark.parametrize(
    "criterion_id, message",
    [("C9.nothing", "isn't in tree v0"), ("C1.indication", "an OR node, not a leaf")],
)
def test_the_aggregator_never_gets_none(criterion_id, message):
    with pytest.raises(ValueError, match=message):
        routing.missing_item(_tree(), criterion_id, REQUESTS)


def test_a_leaf_without_a_request_raises():
    requests = copy.deepcopy(REQUESTS)
    del requests["requests"]["C4.order"]
    with pytest.raises(ValueError, match="no records request for C4.order"):
        routing.missing_item(_tree(), "C4.order", requests)


def test_requests_for_another_tree_version_are_refused():
    with pytest.raises(ValueError, match="for tree v1, not v0"):
        routing.missing_item(_tree(), "C4.order", REQUESTS | {"tree_version": "v1"})


def test_check_requests_finds_every_kind_of_mismatch():
    t = _tree({"C3.care": "judgment"})
    assert routing.check_requests(t, REQUESTS | {"tree_version": "v1"}) == [
        "the requests are for tree v1, not v0",
        "requests for leaves that always need judgment: ['C3.care']",
    ]
    partial = {"tree_version": "v0", "requests": {"C2.rf": "x", "C9.gone": "y"}}
    assert routing.check_requests(t, partial) == [
        "automatable leaves without a request: ['C4.order']",
        "requests for nodes that aren't leaves of the tree: ['C9.gone']",
    ]


def test_the_type_rule_is_track_cs_own():
    assert routing.ALWAYS_ESCALATE is decide.ALWAYS_ESCALATE


@pytest.mark.parametrize(
    "content, message",
    [
        ({"tree_version": "v0"}, "expected tree_version and requests"),
        ({"tree_version": "v0", "requests": {"C2.rf": "  "}}, "C2.rf has no request text"),
    ],
)
def test_a_malformed_requests_file_is_refused(tmp_path, content, message):
    path = tmp_path / "requests.v0.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        routing._load(path)


def test_a_missing_requests_file_is_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(routing, "CRITERIA_DIR", tmp_path)
    with pytest.raises(ValueError, match="no records requests for tree v9"):
        routing.load_requests("v9")


def test_a_caller_cant_change_the_shared_requests():
    mine = routing.load_requests("v1")
    mine["requests"].pop("C8.signed_order")
    assert "C8.signed_order" in routing.load_requests("v1")["requests"]


# ---- The committed requests ----------------------------------------------------------------


def _source_leaves(version):
    src = json.loads(tree.paths(version)[0].read_text(encoding="utf-8"))

    def walk(n):
        yield n
        for c in n.get("children", []):
            yield from walk(c)

    return {n["id"]: n["type"] for n in walk(src["root"]) if n["operator"] == "LEAF"}


COMMITTED = sorted(p.name.split(".")[1] for p in CRITERIA_DIR.iterdir()
                   if p.name.startswith("requests.v") and p.suffix == ".json")  # fmt: skip


def test_v0_and_v1_have_requests():
    assert COMMITTED == ["v0", "v1"]


@pytest.mark.parametrize("version", COMMITTED)
def test_each_requests_file_covers_exactly_its_trees_automatable_leaves(version):
    # CI-safe: the tree source needs no policy text.
    leaves = _source_leaves(version)
    requests = routing.load_requests(version)
    assert requests["tree_version"] == version
    automatable = {i for i, kind in leaves.items() if kind not in {"judgment", "unresolvable"}}
    assert set(requests["requests"]) == automatable


def test_every_frozen_tree_has_a_request_for_each_automatable_leaf():
    for version in verify_cli.load_frozen():
        _, tree_path, _ = tree.paths(version)
        assert routing.check_requests(tree.load_tree(tree_path),
                                      routing.load_requests(version)) == []  # fmt: skip


@pytest.mark.parametrize("version", COMMITTED)
def test_red_flag_requests_say_a_screen_answers_them(version):
    # Rubric Q4/Q18: one documented screen settles a red-flag leaf, so the provider is told so.
    flags = json.loads(tree.paths(version)[2].read_text(encoding="utf-8"))["red_flags"]
    requests = routing.load_requests(version)["requests"]
    for cid in flags:
        assert "A documented red-flag screen also answers this" in requests[cid], cid
    others = [text for cid, text in requests.items() if cid not in flags]
    assert not any("red-flag screen" in text for text in others)


@pytest.mark.parametrize("version", COMMITTED)
def test_requests_never_mention_a_denial(version):
    # There is no denial outcome (D-001); a records request asks, it never refuses.
    text = json.dumps(routing.load_requests(version)).lower()
    assert not any(word in text for word in ("deny", "denial", "denied", "reject"))
