"""A11.1: the reviewer's overrides and the review log (acceptance criterion 7, D-061).

A reviewer who disagrees with a criterion's status picks their own and says why. Each override
is appended to the review log, one JSON line each: the case and criterion, the system's status
and the reviewer's, the reason, the run it was made on, and when.

- **No reviewer name** (no personal information), and the form asks for none.
- **No outcome.** An override changes no Decision and no logged run (D-059), and there is no
  denial to record (D-001): it records one person's reading of one criterion.
- **Append-only.** Nothing here edits or removes a logged override.
"""

import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

from pydantic import BaseModel, ConfigDict

from policylens.schemas import CriterionStatus, Decision

STATUSES: tuple[str, ...] = get_args(CriterionStatus)
REASON_MAX = 1000  # characters
ENV = "POLICYLENS_OVERRIDE_LOG"  # where the deployed service keeps its log (A11.2)


class OverrideRefused(ValueError):
    """The override isn't logged. Nothing was written."""


class Override(BaseModel):
    """One logged override."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    criterion_id: str
    system_status: CriterionStatus
    reviewer_status: CriterionStatus
    reason: str
    run: str  # the served run's name
    tree_sha256: str  # the tree the decision was made under
    decision_git_sha: str  # the commit that made the decision
    logged_at: datetime


def make(decision: Decision, run: str, criterion_id: str, status: str, reason: str,
         now: datetime | None = None) -> Override:  # fmt: skip
    """The override of one criterion of `decision`, checked. Raises OverrideRefused."""
    results = {r.criterion_id: r for r in decision.criterion_results}
    if criterion_id not in results:
        raise OverrideRefused(f"case {decision.case_id} has no criterion {criterion_id!r}")
    if status not in STATUSES:
        raise OverrideRefused(f"status {status!r} isn't one of {', '.join(STATUSES)}")
    if status == results[criterion_id].status:
        raise OverrideRefused(f"{criterion_id} is {status} already: an override changes it")
    reason = reason.replace("\r\n", "\n").strip()
    if not reason:
        raise OverrideRefused("an override needs a reason")
    if len(reason) > REASON_MAX:
        raise OverrideRefused(f"the reason is {len(reason)} characters; the most is {REASON_MAX}")
    p = decision.provenance
    return Override(case_id=decision.case_id, criterion_id=criterion_id,
                    system_status=results[criterion_id].status, reviewer_status=status,
                    reason=reason, run=run, tree_sha256=p.tree_sha256, decision_git_sha=p.git_sha,
                    logged_at=now or datetime.now(UTC))  # fmt: skip


class OverrideLog:
    """The review log: a JSONL file, appended to one override at a time."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()  # the endpoints run in a threadpool

    def append(self, override: Override) -> None:
        line = override.model_dump_json() + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as out:
                out.write(line)
                out.flush()
                os.fsync(out.fileno())

    def read(self, run: str | None = None) -> list[Override]:
        """The logged overrides in the order they were made, only `run`'s if it is given."""
        if not self.path.is_file():
            return []
        with self._lock:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        logged = [Override.model_validate_json(x) for x in lines if x.strip()]
        return [o for o in logged if run is None or o.run == run]
