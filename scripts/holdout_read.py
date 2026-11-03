"""Run a scheduled holdout read (C9.4; PLAN.md §11.3). The evaluation steward runs this by
hand, in their own terminal, never from Claude Code. The runbook is
docs/specs/holdout-read.md.

    POLICYLENS_HOLDOUT_READ=read-1 uv run python scripts/holdout_read.py read-1

It refuses before opening anything unless the read is named in both places, its
pre-registration is merged, the tree is clean, and every holdout file matches Track B's
freeze record (policylens/eval/holdout.py). Each file opened is logged to
evals/holdout_reads.log.
"""

import argparse
import sys
from pathlib import Path

from policylens.config import CRITERIA_DIR
from policylens.eval import holdout


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("read", choices=holdout.READS)
    p.add_argument("--tree", type=Path, default=CRITERIA_DIR / "criteria_tree.v1.json")
    p.add_argument("--red-flags-file", type=Path, default=CRITERIA_DIR / "red_flags.v1.json")
    args = p.parse_args(argv)
    try:
        hr = holdout.HoldoutRead(args.read)
    except holdout.HoldoutRefused as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 2
    out = holdout.run(hr, tree=args.tree, red_flags_file=args.red_flags_file)
    print(f"{args.read} written to {out}. Commit it with {holdout.LOG.name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
