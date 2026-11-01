"""Criterion-type routing and records requests (A8.1, PLAN.md §5, D-021, docs/specs/criteria.md).

A leaf typed JUDGMENT or UNRESOLVABLE always needs judgment, whatever its evidence. It is never
NOT_DOCUMENTED, so the aggregator never asks for its records. Every other leaf has one
plain-language records request, from `data/criteria/requests.<tree version>.json`. It becomes
the `MissingItem.description` when a case comes back INSUFFICIENT_DOCUMENTATION.

    missing_item(tree, "C2.conservative_mgmt")   # → MissingItem with C2's request

Asking for a JUDGMENT, UNRESOLVABLE, internal or unknown node raises rather than returning
None: the aggregator should never ask, and a None would hide that bug.
"""

import copy
import json
from functools import cache
from pathlib import Path

from policylens.config import CRITERIA_DIR
from policylens.decide import ALWAYS_ESCALATE
from policylens.schemas import CriteriaTree, Criterion, MissingItem


def requests_path(version: str) -> Path:
    return CRITERIA_DIR / f"requests.{version}.json"


def needs_judgment(leaf: Criterion) -> bool:
    """§5: a JUDGMENT or UNRESOLVABLE leaf always needs judgment. The set is Track C's own
    `decide.ALWAYS_ESCALATE`, imported so the two can never drift apart."""
    return leaf.type in ALWAYS_ESCALATE


@cache
def _load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if set(data) != {"tree_version", "requests"}:
        raise ValueError(f"{path.name}: expected tree_version and requests, got {sorted(data)}")
    for cid, text in data["requests"].items():
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{path.name}: {cid} has no request text")
    return data


def load_requests(version: str) -> dict:
    """The records requests for one tree version: a copy of the cached file, so a caller that
    changes it changes nothing for anyone else."""
    path = requests_path(version)
    if not path.exists():
        raise ValueError(f"no records requests for tree {version} ({path.name})")
    return copy.deepcopy(_load(path))


def check_requests(tree: CriteriaTree, requests: dict) -> list[str]:
    """Problems with a requests file for this tree: a different tree version, an automatable
    leaf without a request, or a request for a node that can't have one."""
    problems = []
    if requests["tree_version"] != tree.tree_version:
        problems.append(f"the requests are for tree {requests['tree_version']}, "
                        f"not {tree.tree_version}")  # fmt: skip
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    asked = set(requests["requests"])
    if missing := sorted(
        i for i, leaf in leaves.items() if not needs_judgment(leaf) and i not in asked
    ):
        problems.append(f"automatable leaves without a request: {missing}")
    if judged := sorted(i for i in asked if i in leaves and needs_judgment(leaves[i])):
        problems.append(f"requests for leaves that always need judgment: {judged}")
    if unknown := sorted(asked - leaves.keys()):
        problems.append(f"requests for nodes that aren't leaves of the tree: {unknown}")
    return problems


def missing_item(
    tree: CriteriaTree, criterion_id: str, requests: dict | None = None
) -> MissingItem:
    """The records request for one automatable leaf. Raises for a tree-version mismatch, and
    for a JUDGMENT, UNRESOLVABLE, internal or unknown node."""
    requests = load_requests(tree.tree_version) if requests is None else requests
    if requests["tree_version"] != tree.tree_version:
        raise ValueError(f"the requests are for tree {requests['tree_version']}, "
                         f"not {tree.tree_version}")  # fmt: skip
    try:
        node = tree.node(criterion_id)
    except KeyError:
        raise ValueError(f"{criterion_id} isn't in tree {tree.tree_version}") from None
    if node.operator != "LEAF":
        raise ValueError(f"{criterion_id} is an {node.operator} node, not a leaf")
    if needs_judgment(node):
        raise ValueError(f"{criterion_id} is {node.type.value}: it always needs judgment, "
                         "so it never asks for records")  # fmt: skip
    if criterion_id not in requests["requests"]:
        raise ValueError(f"no records request for {criterion_id} in tree {tree.tree_version}")
    return MissingItem(criterion_id=criterion_id, description=requests["requests"][criterion_id])
