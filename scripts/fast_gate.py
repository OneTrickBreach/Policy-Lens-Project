"""The CI eval gate on the fast suite (C9.2; PLAN.md §11.2). See docs/specs/eval-gate.md.

    uv run python scripts/fast_gate.py check [--baseline-ref FETCH_HEAD]   # CI: replayed
    uv run python scripts/fast_gate.py baseline   # rewrite the baseline from the replay
    uv run python scripts/fast_gate.py record     # Track C machine: live models, then replay

`check` exits 1 if the gate fails, and 1 with a refresh message if the replay can't answer.
"""

import argparse
import json
import subprocess
import sys

from policylens.config import REPO_ROOT
from policylens.eval import gate
from policylens.eval.replay import REFRESH, ReplayMiss
from policylens.llm import CacheMiss


def main_baseline(ref: str | None) -> dict | None:
    """The baseline as `ref` has it (main, in CI), else the working tree's."""
    path = gate.RECORDED / "baseline.json"
    if ref:
        rel = path.relative_to(REPO_ROOT).as_posix()
        out = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=REPO_ROOT, capture_output=True,
                             text=True)  # fmt: skip
        if out.returncode == 0:
            return json.loads(out.stdout)
        print(f"no baseline at {ref}; using the working tree's", file=sys.stderr)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=("check", "baseline", "record"))
    p.add_argument("--baseline-ref", help="the git ref whose baseline counts (CI: main)")
    args = p.parse_args(argv)
    suite = gate.Suite.load()
    try:
        if args.command == "record":
            result = gate.record(suite)
        else:
            result = gate.measure(gate.replay_pipeline(), suite)
    except (ReplayMiss, CacheMiss) as e:
        print(f"Eval gate: the replay can't answer ({e}).", file=sys.stderr)
        if isinstance(e, CacheMiss):
            print(f"To refresh, {REFRESH}", file=sys.stderr)
        return 1
    if args.command in ("record", "baseline"):
        path = gate.write_baseline(result)
        print(gate.summary(result, None))
        print(f"baseline written to {path.relative_to(REPO_ROOT).as_posix()}")
        return 0
    baseline = main_baseline(args.baseline_ref)
    print(gate.summary(result, baseline))
    if problems := gate.compare(result, baseline):
        print("Eval gate FAILED:\n" + "\n".join(f"  - {p}" for p in problems), file=sys.stderr)
        return 1
    print("Eval gate passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
