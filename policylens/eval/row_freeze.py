"""The row freeze record (experiment cards, "By people"; Track B's D-042).

Each row owner freezes their row's rules, features, prompts and settings before any more
dev-test gold is labeled, and before dev-test is scored. The record is
`evals/row_freeze.json`: one entry per card row, with its owner, the day it froze, and the
SHA-256 of every file that makes the row. An owner adds their row with `add` when it
freezes. Labeling round 2b opens once the record is `complete()`: every row in it, and no
frozen file changed since. A frozen file that changes is a problem `check` reports (CI runs
it), so a row can't move after the freeze without someone re-freezing it on purpose.

    uv run python -m policylens.eval.row_freeze add --row F2/deep --owner track-c FILE ...
    uv run python -m policylens.eval.row_freeze check

Owners are tracks, not people. The rows are the cards' (docs/experiment-cards/README.md).
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from policylens.config import EVALS_DIR, REPO_ROOT
from policylens.eval.runner import refuse_holdout

ROW_FREEZE = EVALS_DIR / "row_freeze.json"
# card/row -> the track that owns it, as the cards assign them.
ROWS = {
    "F1/rules": "track-c",
    "F1/classical": "track-b",
    "F1/llm_draft": "track-a",
    "F2/baseline": "track-a",
    "F2/classical": "track-b",
    "F2/deep": "track-c",
    "F2/foundation": "track-c",
    "F3/b0": "track-a",
    "F3/classical": "track-b",
    "F3/b1": "track-c",
    "F3/policylens": "track-c",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _repo_path(path: Path) -> str:
    resolved = refuse_holdout(path)
    try:
        return resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        raise ValueError(f"{path}: a frozen file must be inside the repository") from None


def load(path: Path = ROW_FREEZE) -> dict:
    """The record, or an empty one if no row has frozen yet."""
    if not path.exists():
        return {"rows": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def add(row: str, owner: str, files: Sequence[Path], *, path: Path = ROW_FREEZE,
        today: date | None = None) -> dict:  # fmt: skip
    """Freeze one row: record its owner, the day and every file's hash. Re-freezing a row
    replaces its entry."""
    if row not in ROWS:
        raise ValueError(f"unknown row {row!r}; the rows are {sorted(ROWS)}")
    if owner != ROWS[row]:
        raise ValueError(f"{row} is {ROWS[row]}'s row, not {owner}'s")
    if not files:
        raise ValueError("a row freezes at least one file")
    record = load(path)
    record["rows"][row] = {
        "owner": owner,
        "frozen_on": (today or date.today()).isoformat(),
        "files": {_repo_path(Path(f)): _sha256(Path(f)) for f in files},
    }
    record["rows"] = dict(sorted(record["rows"].items()))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    return record


def check(path: Path = ROW_FREEZE, root: Path = REPO_ROOT) -> list[str]:
    """What is wrong with the rows frozen so far: an unknown row or owner, a frozen file
    that is gone or has changed. Rows not frozen yet are no problem here."""
    problems = []
    for row, entry in load(path)["rows"].items():
        if row not in ROWS:
            problems.append(f"{row}: not a card row")
            continue
        if entry.get("owner") != ROWS[row]:
            problems.append(f"{row}: owner {entry.get('owner')!r}, but it is {ROWS[row]}'s")
        for name, digest in entry.get("files", {}).items():
            file = root / name
            if not file.exists():
                problems.append(f"{row}: frozen file {name} is gone")
            elif _sha256(file) != digest:
                problems.append(f"{row}: frozen file {name} changed since {entry['frozen_on']}")
    return problems


def missing(path: Path = ROW_FREEZE) -> list[str]:
    """The card rows not frozen yet."""
    return sorted(ROWS.keys() - load(path)["rows"].keys())


def complete(path: Path = ROW_FREEZE, root: Path = REPO_ROOT) -> bool:
    """Every row is frozen and none has changed since: dev-test may be labeled (round 2b)."""
    return path.exists() and not missing(path) and not check(path, root)


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="freeze one row")
    a.add_argument("--row", required=True, choices=sorted(ROWS))
    a.add_argument("--owner", required=True, choices=sorted(set(ROWS.values())))
    a.add_argument("files", nargs="+", type=Path)
    sub.add_parser("check", help="what is wrong with the record, and which rows are left")
    args = p.parse_args(argv)
    if args.cmd == "add":
        add(args.row, args.owner, args.files)
    problems, left = check(), missing()
    for line in problems:
        print(f"problem: {line}")
    print(f"frozen: {len(ROWS) - len(left)}/{len(ROWS)} rows" + (f"; left: {', '.join(left)}"
                                                                    if left else ""))  # fmt: skip
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
