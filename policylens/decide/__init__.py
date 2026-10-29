"""Aggregation (PLAN.md §5 ⑤): criterion statuses, the AND/OR tree walk and the outcome."""

from policylens.decide.aggregate import (
    ALWAYS_ESCALATE,
    check_red_flags,
    leaf_status,
    missing_for_a_path,
    outcome,
    satisfied,
    satisfying_leaves,
    status_outcome,
    tree_sha256,
    unconfirmed,
)

__all__ = [
    "ALWAYS_ESCALATE",
    "check_red_flags",
    "leaf_status",
    "missing_for_a_path",
    "outcome",
    "satisfied",
    "satisfying_leaves",
    "status_outcome",
    "tree_sha256",
    "unconfirmed",
]
