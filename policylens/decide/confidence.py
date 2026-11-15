"""Structural confidence (PLAN.md §5, D-005): measured from the decision's structure, never
asked of a model.

The components are measured on the leaves of the path the decision rests on: the satisfying
path when there is one, otherwise the whole tree.
- `typed_fraction`: the share of automatable leaves (not JUDGMENT or UNRESOLVABLE);
- `retrieval_agreement`: their mean BM25-versus-dense top-k agreement;
- `self_consistency`: the share whose per-sample statuses agree (0 with fewer than two
  working samples: one sample can't show consistency);
- `all_spans_verified`: no citation for them was rejected by stage 1;
- `min_support_score`: the lowest stage-2 score among their qualifying evidence on MET
  leaves (None when there is none).

`confidence` (v1, C10.2, D-055) is the weakest of the four fractional components (a missing
support score counts as 1), and 0 when a citation on the path failed stage 1: the extractor
claimed something on the approval path that nobody could check. Weakest-link, with no
weights to fit, because 80 dev cases can't fit weights without fitting noise; each component
can only lower it. Rule 5's threshold on it is `decide/thresholds.py`'s.
"""

from collections.abc import Collection, Mapping, Sequence

from policylens.decide.aggregate import ALWAYS_ESCALATE, satisfying_leaves
from policylens.schemas import ConfidenceComponents, CriteriaTree, CriterionResult, CriterionStatus

CONFIDENCE_VERSION = "confidence-v1"


def components(
    tree: CriteriaTree,
    results: Sequence[CriterionResult],
    per_sample: Mapping[str, Sequence[CriterionStatus]],
    agreement: Mapping[str, float],
    *,
    readings: int,
    lost_leaves: Collection[str],
) -> ConfidenceComponents:
    """The D-005 components on the decision's path. `per_sample`: each leaf's per-sample
    statuses; `agreement`: each leaf's retrieval agreement; `readings`: how many samples
    worked; `lost_leaves`: leaves with a citation stage 1 rejected."""
    final = {r.criterion_id: r.status for r in results}
    path = [tree.node(cid) for cid in satisfying_leaves(tree.root, final)]
    on_path = {leaf.id for leaf in path}
    typed = sum(leaf.type not in ALWAYS_ESCALATE for leaf in path) / len(path)
    agree = sum(agreement[leaf.id] for leaf in path) / len(path)
    consistent = (
        sum(len(set(per_sample[leaf.id])) == 1 for leaf in path) / len(path)
        if readings >= 2
        else 0.0
    )
    met_scores = [e.support_score for r in results
                  if r.criterion_id in on_path and r.status == "MET"
                  for e in r.evidence if e.qualifies]  # fmt: skip
    return ConfidenceComponents(
        typed_fraction=typed,
        retrieval_agreement=agree,
        self_consistency=consistent,
        all_spans_verified=not (set(lost_leaves) & on_path),
        min_support_score=min(met_scores) if met_scores else None,
    )


def confidence_v0(c: ConfidenceComponents) -> float:
    """v0: the weakest fractional component; a missing support score counts as 1."""
    support = 1.0 if c.min_support_score is None else c.min_support_score
    return min(c.typed_fraction, c.retrieval_agreement, c.self_consistency, support)


def confidence(c: ConfidenceComponents) -> float:
    """v1 (D-055): v0's weakest component, and 0 when a citation on the path failed stage 1."""
    return confidence_v0(c) if c.all_spans_verified else 0.0
