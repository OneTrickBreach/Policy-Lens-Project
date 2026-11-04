"""Rebuild the logged baselines from a fresh clone: one command, no GPU, no API key (E9.3).

    uv run python scripts/reproduce.py           # check everything; about 10 seconds
    uv run python scripts/reproduce.py --log     # Track C: log the three runs to evals/results/
    uv run python scripts/reproduce.py record    # Track C machine: live models, then replay

`check` verifies the environment, the data version and the split, runs B0, B1 and the
PolicyLens pipeline on the smoke subset (validation's silver pool, 40 cases; B1 and the
pipeline from recorded model outputs), and compares every number with its logged run in
evals/results/. It exits 0 when everything matches, 1 otherwise. See docs/reproducing.md.
"""

import argparse
import json
import sys
import time

from policylens.eval import reproduce
from policylens.eval.replay import ReplayMiss
from policylens.llm import CacheMiss


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", nargs="?", default="check", choices=("check", "record"))
    p.add_argument("--log", action="store_true",
                   help="first log the three runs to evals/results/ and point the suite at "
                   "them, then check: when the code or the labels change. Needs a clean "
                   "tree: commit first")  # fmt: skip
    p.add_argument("--suffix", default="",
                   help="added to the logged runs' names, e.g. -nov3-silver, when runs of "
                   "the same day already exist")  # fmt: skip
    args = p.parse_args(argv)
    if args.suffix and not args.log:
        p.error("--suffix goes with --log")
    suite = reproduce.Suite.load()
    start = time.perf_counter()
    try:
        if args.command == "record":
            for system, numbers in reproduce.record(suite).items():
                print(f"{system}: recorded; the replay reproduces the live run")
                print(json.dumps(numbers["pools"][suite.pool]["coverage"]))
            print("Recording replaced: evals/suites/repro/. Now run with --log.")
            return 0
        if args.log:
            try:
                logged = reproduce.log(suite, suffix=args.suffix)
            except (RuntimeError, FileExistsError, ValueError) as e:
                print(f"Not logged: {e}", file=sys.stderr)
                return 1
            data = json.loads(reproduce.SUITE.read_text(encoding="utf-8"))
            data["logged"] = logged
            reproduce.SUITE.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8",
                                       newline="\n")  # fmt: skip
            for system, folder in logged.items():
                print(f"logged {system}: {folder}")
            suite = reproduce.Suite.load()
            reproduce.write_tables(suite)
            print(
                "Rewrote the README's baseline table and evals/results/README.md's current "
                "runs from them. Commit the runs, the suite and both files together."
            )
        print(f"PolicyLens: reproducing the logged baselines on {suite.cases_file.name}'s "
              f"{suite.pool} pool\n")  # fmt: skip
        lines, problems = reproduce.check(suite)
    except (ReplayMiss, CacheMiss) as e:
        print(f"The replay can't answer ({e}).", file=sys.stderr)
        print(f"To refresh, {reproduce.REFRESH}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    seconds = time.perf_counter() - start
    if problems:
        print(f"\nNOT reproduced ({seconds:.0f} s):", file=sys.stderr)
        for line in problems:
            print(f"  - {line}", file=sys.stderr)
        return 1
    print(f"\nReproduced: every decision and number matches its logged run ({seconds:.0f} s, "
          "no GPU, no key; timing isn't compared).")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
