"""Rule 5's threshold and the risk–coverage curve it is chosen from (C10.2, PLAN.md §11.1).

- **The curve.** For each candidate threshold τ (every confidence a would-be approval has),
  the cases that auto-approve are the would-be approvals with confidence ≥ τ. Coverage is
  their share of all cases; risk is the share of them whose gold-derived outcome is not
  AUTO_APPROVE (a false approval), with its Wilson interval. Gold and silver are separate
  curves (§11.1).
- **The operating point rule** (`operating_point`, fixed before any curve was drawn): the
  lowest τ at which no dev pool has a false approval. Raising τ only removes approvals, so
  every higher τ keeps that. If even the highest-confidence would-be approval is a false
  one, no threshold approves: the point is recorded as approving nothing.
- **Per verifier.** The confidence includes the lowest stage-2 score on the approval path,
  so a new verifier moves the curve: card F2's technical-debt note ("any verifier change
  forces F3's threshold to be chosen again"). `OPERATING_POINTS` maps a verifier's name to
  its recorded threshold, and a verifier with none approves nothing in gate mode
  (`threshold_for` returns infinity). In advisory mode (D-047) nothing approves anyway.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass

from policylens.eval.wilson import wilson

# Recorded by the C10.2 decision record (D-055), one per verifier, before holdout read #2
# (§11.1), from evals/results/2026-11-15-c10.2-risk-coverage-*. The pinned DeBERTa-v3-large
# has none: no validation case would approve under it, so it approves nothing.
OPERATING_POINTS: dict[str, float] = {
    # C10.3's checkpoint (D-056), named with its weights' hash. Set by one would-be approval
    # (a silver validation case, correct); no gold validation case would approve.
    "policylens-verifier-v1/lr3e-05-won-e5-s20261030@6d3664b6333a": 0.3161375661375661,
    # Card F3's classical row (Track B), its own confidence (classical-confidence-v1), fitted to
    # convergence. Set by a silver validation case (correct); the silver case just below it is
    # a false approval. It approves 1 silver and 3 gold validation cases.
    "baseline:classical-f3-v1@957883dd7ad1": 0.8476276170452934,
}


def threshold_for(verifier: str) -> float:
    """The verifier's recorded threshold; infinity (nothing approves) when it has none."""
    return OPERATING_POINTS.get(verifier, math.inf)


@dataclass(frozen=True)
class Point:
    case_id: str
    pool: str
    would_approve: bool  # the outcome in gate mode, before rule 5
    confidence: float
    gold: str  # the gold-derived outcome


def curve(points: Sequence[Point]) -> list[dict]:
    """One row per candidate threshold, lowest first, plus a last row approving nothing."""
    n = len(points)
    taus = sorted({p.confidence for p in points if p.would_approve})
    rows = []
    for tau in [*taus, math.inf]:
        approved = [p for p in points if p.would_approve and p.confidence >= tau]
        false = sum(p.gold != "AUTO_APPROVE" for p in approved)
        rows.append({
            "threshold": None if math.isinf(tau) else tau,
            "approved": len(approved),
            "false_approvals": false,
            "coverage": asdict(wilson(len(approved), n)),
            "risk": asdict(wilson(false, len(approved))) if approved else None,
        })  # fmt: skip
    return rows


def operating_point(pools: Mapping[str, Sequence[Point]]) -> dict:
    """The lowest threshold at which no pool has a false approval (the rule above)."""
    candidates = sorted({p.confidence for ps in pools.values() for p in ps if p.would_approve})
    for tau in candidates:
        if all(not any(p.would_approve and p.confidence >= tau and p.gold != "AUTO_APPROVE"
                       for p in ps) for ps in pools.values()):  # fmt: skip
            approved = {pool: sum(p.would_approve and p.confidence >= tau for p in ps)
                        for pool, ps in pools.items()}  # fmt: skip
            return {"threshold": tau, "approves": True, "approved": approved}
    reason = ("no case would approve in gate mode" if not candidates
              else "every threshold leaves a false approval")  # fmt: skip
    return {"threshold": None, "approves": False, "approved": dict.fromkeys(pools, 0),
            "reason": reason}  # fmt: skip
