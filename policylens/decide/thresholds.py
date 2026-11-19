"""Rule 5's threshold and the risk–coverage curve it is chosen from (C10.2, PLAN.md §11.1).

- **The curve.** For each candidate threshold τ (every confidence a would-be approval has),
  the cases that auto-approve are the would-be approvals with confidence ≥ τ. Coverage is
  their share of all cases; risk is the share of them whose gold-derived outcome is not
  AUTO_APPROVE (a false approval), with its Wilson interval. Gold and silver are separate
  curves (§11.1).
- **The operating point rule** (`operating_point`, fixed before any curve was drawn): the
  lowest candidate τ (a would-be approval's confidence) at which no dev pool has a false
  approval, so the point is always a real case's confidence (D-055, Decision 3). Raising τ
  only removes approvals, so every higher τ keeps that. If even the highest-confidence
  would-be approval is a false one, no threshold approves: the point is recorded as
  approving nothing.
- **Per verifier.** The confidence includes the lowest stage-2 score on the approval path,
  so a new verifier moves the curve: card F2's technical-debt note ("any verifier change
  forces F3's threshold to be chosen again"). `OPERATING_POINTS` maps a verifier's name to
  its recorded threshold, and a verifier with none approves nothing in gate mode
  (`threshold_for` returns infinity). In advisory mode (D-047) nothing approves anyway.
- **Other rows' points** (card F2's and F3's classical rows) aren't in this file. Each row
  records its own in `policylens/operating_points/<row>.json` and freezes that file with its
  row (D-042), so recording one changes no file of F3/policylens's (Track B, Nov 18). A row's
  file may name only another row's model, as the hooks name it (`classical…@<12 hex>` for a
  stage-2 scorer, `baseline:classical…@<12 hex>` for card F3's system), and never a
  verifier with a point here: so no row's file can move PolicyLens's own points.
"""

import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from policylens.eval.wilson import wilson

# Recorded by the C10.2 decision record (D-055), one per verifier, before holdout read #2
# (§11.1), from evals/results/2026-11-15-c10.2-risk-coverage-*. The pinned DeBERTa-v3-large
# has none: no validation case would approve under it, so it approves nothing.
OPERATING_POINTS: dict[str, float] = {
    # C10.3's checkpoint (D-056), named with its weights' hash. Set by one would-be approval
    # (a silver validation case, correct); no gold validation case would approve.
    "policylens-verifier-v1/lr3e-05-won-e5-s20261030@6d3664b6333a": 0.3161375661375661,
}


ROW_POINTS_DIR = Path(__file__).resolve().parents[1] / "operating_points"
# The hooks' names for another row's model (plugins.py, baselines/classical.py, verify/nli.py).
ROW_VERIFIER = re.compile(r"(baseline:)?classical[a-z0-9.-]*@[0-9a-f]{12}")
ROW_KEYS = {"row", "verifier", "threshold", "curve", "note"}


def row_points(directory: Path | None = None) -> dict[str, float]:
    """Other rows' recorded thresholds by verifier, one file per row (above). Raises for a
    file that names anything but another row's model, a verifier already recorded (here or
    in another file), or a threshold outside [0, 1]."""
    directory = ROW_POINTS_DIR if directory is None else directory
    out: dict[str, float] = {}
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or set(data) != ROW_KEYS:
            raise ValueError(f"{path.name}: a row's point file has exactly {sorted(ROW_KEYS)}")
        verifier, tau = data["verifier"], data["threshold"]
        if not isinstance(verifier, str) or not ROW_VERIFIER.fullmatch(verifier):
            raise ValueError(
                f"{path.name}: {verifier!r} isn't another row's model as the hooks name it "
                "(classical…@<12 hex>, or baseline:classical…@<12 hex>)"
            )
        if verifier in OPERATING_POINTS:
            raise ValueError(f"{path.name}: {verifier} has its point in thresholds.py")
        if verifier in out:
            raise ValueError(f"{path.name}: {verifier} already has a point in another file")
        if isinstance(tau, bool) or not isinstance(tau, int | float) or not 0 <= tau <= 1:
            raise ValueError(f"{path.name}: the threshold must be a number in [0, 1], not {tau!r}")
        out[verifier] = float(tau)
    return out


def threshold_for(verifier: str) -> float:
    """The verifier's recorded threshold; infinity (nothing approves) when it has none.
    PolicyLens's own points come first, and no row's file can name one of them."""
    if verifier in OPERATING_POINTS:
        return OPERATING_POINTS[verifier]
    return row_points().get(verifier, math.inf)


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
    """The lowest candidate threshold, a would-be approval's confidence, at which no pool
    has a false approval (the rule above)."""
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
