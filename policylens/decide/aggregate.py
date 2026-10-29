"""The PLAN.md §5 decision rules, version 0: leaf status, tree walk, outcome precedence.

Used by the baselines now; C10.1 finalizes the rules and records them as an ADR. Not yet
here: the confidence threshold (rule 5) and the uncertain-red-flag rule (rule 3), which need
the tree to mark its red-flag leaves.
"""

import hashlib
from collections.abc import Mapping, Sequence

from policylens.schemas import CriteriaTree, Criterion, CriterionStatus, CriterionType, Evidence
from policylens.schemas.results import Outcome

ALWAYS_ESCALATE = {CriterionType.JUDGMENT, CriterionType.UNRESOLVABLE}


def leaf_status(leaf: Criterion, evidence: Sequence[Evidence]) -> CriterionStatus:
    """§5: qualifying SUPPORTS only → MET; qualifying REFUTES only → NOT_MET; both →
    NEEDS_JUDGMENT; neither → NOT_DOCUMENTED. JUDGMENT and UNRESOLVABLE leaves always
    need judgment, whatever their evidence."""
    if leaf.type in ALWAYS_ESCALATE:
        return "NEEDS_JUDGMENT"
    supports = any(e.qualifies and e.stance == "SUPPORTS" for e in evidence)
    refutes = any(e.qualifies and e.stance == "REFUTES" for e in evidence)
    if supports and refutes:
        return "NEEDS_JUDGMENT"
    if supports:
        return "MET"
    if refutes:
        return "NOT_MET"
    return "NOT_DOCUMENTED"


def satisfied(node: Criterion, status: Mapping[str, CriterionStatus]) -> bool:
    """The node holds using MET leaves only: AND needs every child, OR any."""
    if node.operator == "LEAF":
        return status[node.id] == "MET"
    held = (satisfied(c, status) for c in node.children)
    return all(held) if node.operator == "AND" else any(held)


def missing_for_a_path(node: Criterion, status: Mapping[str, CriterionStatus]) -> list[str] | None:
    """The NOT_DOCUMENTED leaves whose records would complete the easiest satisfying path,
    or None if every path is blocked by a NOT_MET or NEEDS_JUDGMENT leaf."""
    if node.operator == "LEAF":
        s = status[node.id]
        return [] if s == "MET" else [node.id] if s == "NOT_DOCUMENTED" else None
    parts = [missing_for_a_path(c, status) for c in node.children]
    if node.operator == "AND":
        if any(p is None for p in parts):
            return None
        return [leaf for p in parts for leaf in p]
    open_paths = [p for p in parts if p is not None]
    return min(open_paths, key=len) if open_paths else None  # ties: the first child


def outcome(tree: CriteriaTree, status: Mapping[str, CriterionStatus]) -> tuple[Outcome, list[str]]:
    """(outcome, the leaves to request records for). §5 rules 1, 2 and 4; never a denial."""
    if unknown := {leaf.id for leaf in tree.leaves()} - status.keys():
        raise ValueError(f"no status for leaves {sorted(unknown)}")
    if satisfied(tree.root, status):
        return "AUTO_APPROVE", []
    missing = missing_for_a_path(tree.root, status)
    if missing is None:
        return "ESCALATE", []
    return "INSUFFICIENT_DOCUMENTATION", missing


def tree_sha256(tree: CriteriaTree) -> str:
    """A stable hash of the tree's content, for Provenance."""
    return hashlib.sha256(tree.model_dump_json().encode("utf-8")).hexdigest()
