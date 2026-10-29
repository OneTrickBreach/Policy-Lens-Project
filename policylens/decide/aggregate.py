"""The PLAN.md §5 decision rules, version 0: leaf status, tree walk, outcome precedence.

Used by the baselines and the gold derivation; C10.1 finalizes the rules and records them
as an ADR. Not here yet: the confidence threshold (rule 5), and rule 3's "the three
extraction samples disagree" (C8.2).

Rule 3 (D-021) needs to know which leaves are red flags, and the tree schema can't say so
yet. Until a schema change adds that, every caller passes `red_flags` explicitly: the IDs of
the red-flag leaves, or an empty set to state that the tree has none. It is required, so
nobody can forget it and quietly turn a doubtful red flag into a records request.
"""

import hashlib
from collections.abc import Collection, Mapping, Sequence

from policylens.schemas import (
    CriteriaTree,
    Criterion,
    CriterionResult,
    CriterionStatus,
    CriterionType,
    Evidence,
)
from policylens.schemas.results import Outcome

ALWAYS_ESCALATE = {CriterionType.JUDGMENT, CriterionType.UNRESOLVABLE}


def leaf_status(leaf: Criterion, evidence: Sequence[Evidence]) -> CriterionStatus:
    """§5: qualifying SUPPORTS only → MET; qualifying REFUTES only → NOT_MET; both →
    NEEDS_JUDGMENT; neither → NOT_DOCUMENTED. JUDGMENT and UNRESOLVABLE leaves always
    need judgment, whatever their evidence.

    One case §5 and §7.3 disagree on (open since C5.4): spans that passed stage 1 but that
    stage 2 didn't accept, and nothing that qualifies. §5 calls that NOT_DOCUMENTED; §7.3 says
    NOT_DOCUMENTED has no verified evidence, and the schema enforces it. v0 reads it as
    NEEDS_JUDGMENT: the chart does say something (a near-miss, a contradicted span), so a
    nurse looks rather than the provider being asked for records (D-002). C10.1 decides.
    """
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
    if any(e.span_verified for e in evidence):
        return "NEEDS_JUDGMENT"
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


def check_red_flags(tree: CriteriaTree, red_flags: Collection[str]) -> frozenset[str]:
    leaves = {leaf.id for leaf in tree.leaves()}
    if unknown := set(red_flags) - leaves:
        raise ValueError(f"red flags that aren't leaves of the tree: {sorted(unknown)}")
    return frozenset(red_flags)


def outcome(
    tree: CriteriaTree, results: Sequence[CriterionResult], *, red_flags: Collection[str]
) -> tuple[Outcome, list[str]]:
    """(outcome, the leaves to request records for), from one result per leaf. Never a denial.

    Rule 1: the tree holds on MET leaves and every span on every MET result passed both stages
    → AUTO_APPROVE. A MET result that also carries a verified span stage 2 didn't accept (a
    near-miss beside a real support, or a refutation stage 2 couldn't confirm) blocks
    approval, so the case goes to a nurse: ESCALATE. The one exception is a REFUTES span
    judged CONTRADICTED: stage 2 read it as supporting the claim, so it refutes nothing.
    Rules 2 to 4 are in `status_outcome`.
    """
    by_id = {r.criterion_id: r for r in results}
    if unknown := {leaf.id for leaf in tree.leaves()} - by_id.keys():
        raise ValueError(f"no result for leaves {sorted(unknown)}")
    status = {cid: r.status for cid, r in by_id.items()}
    result, missing = status_outcome(tree, status, red_flags=red_flags)
    if result == "AUTO_APPROVE" and any(
        r.status == "MET" and any(unconfirmed(e) for e in r.evidence) for r in results
    ):
        return "ESCALATE", []
    return result, missing


def unconfirmed(e: Evidence) -> bool:
    """A span that passed stage 1 but that stage 2 didn't accept, and that might still
    count against approval. A REFUTES span judged CONTRADICTED supports the claim instead."""
    if e.qualifies or (e.stance == "REFUTES" and e.support_verdict == "CONTRADICTED"):
        return False
    return e.stance == "SUPPORTS" or e.span_verified


def satisfying_leaves(node: Criterion, status: Mapping[str, CriterionStatus]) -> list[str]:
    """If `node` holds on MET leaves: the leaves of its first satisfying path (OR: the first
    child that holds; AND: every child). If it doesn't hold: every leaf below it."""
    if not satisfied(node, status):
        return [n.id for n in node.walk() if n.operator == "LEAF"]
    if node.operator == "LEAF":
        return [node.id]
    if node.operator == "OR":
        child = next(c for c in node.children if satisfied(c, status))
        return satisfying_leaves(child, status)
    return [leaf for child in node.children for leaf in satisfying_leaves(child, status)]


def status_outcome(
    tree: CriteriaTree, status: Mapping[str, CriterionStatus], *, red_flags: Collection[str]
) -> tuple[Outcome, list[str]]:
    """The §5 tree walk on statuses alone.

    Rule 1 (without its span check): the tree holds on MET leaves → AUTO_APPROVE.
    Rule 2: every satisfying path blocked by NOT_MET or NEEDS_JUDGMENT → ESCALATE.
    Rule 3 (D-021): a red-flag leaf needs judgment → ESCALATE, never a records request.
    Rule 4: otherwise only records are missing → INSUFFICIENT_DOCUMENTATION.

    `outcome()` adds rule 1's span check; eval/derive.py uses this on gold statuses, whose
    evidence a person has already confirmed.
    """
    flags = check_red_flags(tree, red_flags)
    if unknown := {leaf.id for leaf in tree.leaves()} - status.keys():
        raise ValueError(f"no status for leaves {sorted(unknown)}")
    if satisfied(tree.root, status):
        return "AUTO_APPROVE", []
    missing = missing_for_a_path(tree.root, status)
    if missing is None:
        return "ESCALATE", []
    if any(status[leaf] == "NEEDS_JUDGMENT" for leaf in flags):
        return "ESCALATE", []
    return "INSUFFICIENT_DOCUMENTATION", missing


def tree_sha256(tree: CriteriaTree) -> str:
    """A stable hash of the tree's content, for Provenance."""
    return hashlib.sha256(tree.model_dump_json().encode("utf-8")).hexdigest()
