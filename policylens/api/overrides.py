"""A11.1: the reviewer's overrides and the review log (acceptance criterion 7, D-061).

A reviewer who disagrees with a criterion's status picks their own and says why. Each override
is appended to the review log, one JSON line each: the case and criterion, the system's status
and the reviewer's, the reason, the run it was made on, and when.

- **No reviewer name** (no personal information), and the form asks for none.
- **No outcome.** An override changes no Decision and no logged run (D-059), and there is no
  denial to record (D-001): it records one person's reading of one criterion.
- **Append-only.** Nothing here edits or removes a logged override.
- **Never a label.** Overrides never become gold labels and never enter a metric (D-061).

A line of the log that can't be read (a torn write, a hand edit) is reported by its line number
and skipped, so one bad line never hides the others or breaks a page. The log has a size cap
(LOG_MAX_BYTES), so a public form can't fill the share (A11.2).
"""

import os
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

from pydantic import BaseModel, ConfigDict, ValidationError

from policylens.schemas import CriterionStatus, Decision

STATUSES: tuple[str, ...] = get_args(CriterionStatus)
REASON_MAX = 1000  # characters
ENV = "POLICYLENS_OVERRIDE_LOG"  # where the deployed service keeps its log (A11.2)
# About 1,400 overrides with the longest reason, each line at most ~1.4 KB. Every page reads the
# whole log, so it stays small; a full log refuses new overrides and keeps the old ones.
LOG_MAX_BYTES = 2_000_000


class OverrideRefused(ValueError):
    """The override isn't logged. Nothing was written."""


class LogFull(OverrideRefused):
    """The review log is at its size cap. Nothing was written."""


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


@dataclass(frozen=True)
class Scan:
    """The log as read: its overrides in the order they were made, and the numbers (from 1) of
    the lines that couldn't be read, which are skipped."""

    overrides: list[Override]
    unreadable: list[int]


class OverrideLog:
    """The review log: a JSONL file, appended to one override at a time. The lock covers one
    process. The deployed service runs one replica (A11.2), so no other process writes it."""

    def __init__(self, path: Path, max_bytes: int = LOG_MAX_BYTES):
        self.path = Path(path)
        self.max_bytes = max_bytes
        self._lock = threading.Lock()  # the endpoints run in a threadpool

    def append(self, override: Override) -> None:
        """Append one override, or raise LogFull with nothing written. A last line left without
        its newline (a torn write) is ended first, so it can't swallow this one."""
        line = (override.model_dump_json() + "\n").encode("utf-8")
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            size = self.path.stat().st_size if self.path.is_file() else 0
            if size:
                with self.path.open("rb") as last:
                    last.seek(-1, os.SEEK_END)
                    if last.read(1) != b"\n":
                        line = b"\n" + line
            if size + len(line) > self.max_bytes:
                raise LogFull(f"the review log is full ({self.max_bytes:,} bytes), so no more "
                              "overrides can be logged on this deployment")  # fmt: skip
            with self.path.open("ab") as out:
                out.write(line)
                out.flush()
                os.fsync(out.fileno())

    def scan(self) -> Scan:
        """Every override in the log, and the lines that couldn't be read. Each line is decoded
        on its own, so a bad byte spoils only its line."""
        if not self.path.is_file():
            return Scan([], [])
        with self._lock:
            raw = self.path.read_bytes()
        logged, unreadable = [], []
        for number, line in enumerate(raw.split(b"\n"), 1):
            if not line.strip():
                continue
            try:
                logged.append(Override.model_validate_json(line.decode("utf-8")))
            except (UnicodeDecodeError, ValidationError):
                unreadable.append(number)
        return Scan(logged, unreadable)

    def read(self, run: str | None = None) -> list[Override]:
        """The logged overrides in the order they were made, only `run`'s if it is given."""
        return [o for o in self.scan().overrides if run is None or o.run == run]

    def check(self) -> Scan:
        """The start-up check: the log can be appended to (creating it if need be: an OSError
        says why not), and how it reads."""
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("ab"):
                pass
        return self.scan()
