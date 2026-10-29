"""Aggregation (PLAN.md §5 ⑤): criterion statuses, the AND/OR tree walk and the outcome."""

from policylens.decide.aggregate import (
    ALWAYS_ESCALATE,
    leaf_status,
    missing_for_a_path,
    outcome,
    satisfied,
    status_outcome,
    tree_sha256,
)

__all__ = [
    "ALWAYS_ESCALATE",
    "leaf_status",
    "missing_for_a_path",
    "outcome",
    "satisfied",
    "status_outcome",
    "tree_sha256",
]
