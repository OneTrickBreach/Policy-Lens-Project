"""Rebuild the logged baselines from a fresh clone: one command, no GPU, no API key (E9.3).

    uv run python scripts/reproduce.py                        # check everything; seconds
    uv run python scripts/reproduce.py --log --suite gold     # Track C: log a suite's 3 runs
    uv run python scripts/reproduce.py record --suite gold    # Track C machine: live models

`check` verifies the environment, the data version and the split, runs B0, B1 and the
PolicyLens pipeline on each smoke-subset suite (validation's 40 silver-labeled cases, then its
40 gold-labeled cases; B1 and the pipeline from recorded model outputs), and compares every
number with its logged run in evals/results/. It exits 0 when everything matches, 1 otherwise.
See docs/reproducing.md.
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
    p.add_argument("--suite", choices=("silver", "gold"),
                   help="the suite to record or log (required for record and --log); the "
                   "check always runs every suite")  # fmt: skip
    args = p.parse_args(argv)
    if args.suffix and not args.log:
        p.error("--suffix goes with --log")
    if (args.command == "record" or args.log) and not args.suite:
        p.error("record and --log need --suite silver or --suite gold")
    suites = reproduce.suites()
    chosen = next((s for s in suites if s.pool == args.suite), None)
    start = time.perf_counter()
    try:
        if args.command == "record":
            for system, numbers in reproduce.record(chosen).items():
                print(f"{system}: recorded; the replay reproduces the live run")
                print(json.dumps(numbers["pools"][chosen.pool]["coverage"]))
            print(f"Recording replaced: {chosen.recording.name}/. Now run with --log.")
            return 0
        if args.log:
            try:
                logged = reproduce.log(chosen, suffix=args.suffix)
            except (RuntimeError, FileExistsError, ValueError) as e:
                print(f"Not logged: {e}", file=sys.stderr)
                return 1
            data = json.loads(chosen.path.read_text(encoding="utf-8"))
            data["logged"] = logged
            chosen.path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8",
                                   newline="\n")  # fmt: skip
            for system, folder in logged.items():
                print(f"logged {system}: {folder}")
            suites = reproduce.suites()
            reproduce.write_tables(suites)
            print(
                "Rewrote the README's baseline table and evals/results/README.md's current "
                "runs from them. Commit the runs, the suite and both files together."
            )
        pools = " and ".join(f"{s.pool}" for s in suites)
        print(f"PolicyLens: reproducing the logged baselines on {suites[0].cases_file.name}'s "
              f"{pools} pools\n")  # fmt: skip
        lines, problems = reproduce.check(suites)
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
