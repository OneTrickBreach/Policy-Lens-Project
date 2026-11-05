"""Check or rewrite the data version record, data/data_version.json (E9.3, WC4).

    uv run python scripts/data_version.py check   # CI and reproduce.py: exits 1 on a difference
    uv run python scripts/data_version.py write   # in the change that changes data or a pin

The holdout's guarded paths are never opened (D-008): the holdout hashes file covers them.
"""

import argparse
import sys

from policylens.eval import data_version


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=("check", "write"))
    args = p.parse_args(argv)
    if args.command == "write":
        record = data_version.write()
        print(f"Wrote data/data_version.json: {len(record['files'])} files")
        return 0
    if found := data_version.problems():
        print("Data version: the record and the data differ:", file=sys.stderr)
        for line in found:
            print(f"  - {line}", file=sys.stderr)
        print("If this change meant to change the data, rewrite the record in it: "
              "uv run python scripts/data_version.py write", file=sys.stderr)  # fmt: skip
        return 1
    n = len(data_version.read()["files"])
    print(f"Data version: all {n} committed data files match data/data_version.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
