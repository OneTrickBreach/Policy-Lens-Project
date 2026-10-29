"""Download the pinned local models (PLAN.md §10.1) into .cache/hf/hub: 5.85 GB (5.45 GiB) in all.

Only the files listed in policylens/local_models.py are fetched, at their pinned revisions.
Track C machine only; ask the team before running it anywhere else.

    uv run python scripts/fetch_models.py            # all four
    uv run python scripts/fetch_models.py embedder   # one role
"""

import sys

from policylens.local_models import MODELS, fetch


def main(roles: list[str]) -> None:
    for role in roles or list(MODELS):
        m = MODELS[role]
        print(f"{role}: {m.repo}@{m.revision[:8]} ...", flush=True)
        where = fetch(role)
        size = sum(f.stat().st_size for f in where.rglob("*") if f.is_file()) / 1e9
        print(f"  {where} ({size:.2f} GB)", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
