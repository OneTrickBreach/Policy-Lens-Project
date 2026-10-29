"""Gold case outcomes, derived from criterion labels and the tree (D-007, PLAN.md §11.1).

There is no case-level label to read. The outcome a case should get comes from the same §5
tree walk the system uses, run on the gold statuses, with two rules:
- A JUDGMENT or UNRESOLVABLE leaf counts as NEEDS_JUDGMENT whatever its label says, because
  no system may auto-approve on it. A case is "AUTO_APPROVE-eligible" only through
  automatable leaves.
- Gold evidence is confirmed by a person, so a gold MET needs no span check.

Several labels for one (case, criterion), as on the 30 triple-labeled cases, resolve to the
adjudicated one, or to the shared status if every annotator agrees. A disagreement nobody has
adjudicated is an error, never a silent pick. Written by Track C; reviewed by A or B.
"""

from collections import defaultdict
from collections.abc import Sequence

from policylens import decide
from policylens.schemas import CriteriaTree, CriterionStatus, GoldLabel
from policylens.schemas.results import Outcome


def resolve(labels: Sequence[GoldLabel]) -> dict[tuple[str, str], GoldLabel]:
    """One label per (case, criterion)."""
    groups: dict[tuple[str, str], list[GoldLabel]] = defaultdict(list)
    for label in labels:
        groups[(label.case_id, label.criterion_id)].append(label)
    resolved, conflicts = {}, []
    for key, group in groups.items():
        adjudicated = [g for g in group if g.adjudicated]
        if len(adjudicated) > 1:
            conflicts.append(f"{key}: {len(adjudicated)} adjudicated labels")
        elif adjudicated:
            resolved[key] = adjudicated[0]
        elif len({g.status for g in group}) == 1:
            resolved[key] = group[0]
        else:
            statuses = sorted({g.status for g in group})
            conflicts.append(f"{key}: annotators disagree ({', '.join(statuses)})")
    if conflicts:
        raise ValueError("unresolved gold labels: " + "; ".join(sorted(conflicts)[:5]))
    return resolved


def gold_statuses(
    tree: CriteriaTree, labels: Sequence[GoldLabel]
) -> dict[str, dict[str, CriterionStatus]]:
    """Per case, the status of every leaf, with non-automatable leaves as NEEDS_JUDGMENT."""
    leaves = {leaf.id: leaf for leaf in tree.leaves()}
    by_case: dict[str, dict[str, CriterionStatus]] = defaultdict(dict)
    for (case_id, criterion_id), label in resolve(labels).items():
        if criterion_id not in leaves:
            raise ValueError(f"{case_id}: a label for {criterion_id}, which isn't a leaf")
        leaf = leaves[criterion_id]
        by_case[case_id][criterion_id] = (
            "NEEDS_JUDGMENT" if leaf.type in decide.ALWAYS_ESCALATE else label.status
        )
    for case_id, status in by_case.items():
        if missing := sorted(leaves.keys() - status.keys()):
            raise ValueError(f"{case_id}: no gold label for {missing}")
    return dict(by_case)


def derive_outcomes(tree: CriteriaTree, labels: Sequence[GoldLabel]) -> dict[str, Outcome]:
    """The gold-derived outcome of every labeled case."""
    return {
        case_id: decide.status_outcome(tree, status)[0]
        for case_id, status in gold_statuses(tree, labels).items()
    }
