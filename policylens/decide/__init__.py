"""Aggregation (PLAN.md §5 ⑤): criterion statuses, the AND/OR tree walk and the outcome."""

from policylens.decide.aggregate import (
    leaf_status,
    missing_for_a_path,
    outcome,
    satisfied,
    tree_sha256,
)

__all__ = ["leaf_status", "missing_for_a_path", "outcome", "satisfied", "tree_sha256"]
