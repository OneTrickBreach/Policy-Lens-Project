"""Baselines B0 and B1 (PLAN.md §11.1): what PolicyLens is measured against.

Baselines have no stage-2 verifier, yet the schema lets a criterion be MET only on a
verified, ENTAILED span. So a baseline records its own verdict, under a verifier ID that
starts with BASELINE_PREFIX (D-025). Stage-2 metrics count real verifiers only.
"""

import subprocess

from policylens.config import REPO_ROOT

BASELINE_PREFIX = "baseline:"


def is_baseline(verifier: str | None) -> bool:
    return bool(verifier) and verifier.startswith(BASELINE_PREFIX)


def git_sha() -> str:
    """The commit the run comes from, for Provenance."""
    out = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    )
    return out.stdout.strip()
