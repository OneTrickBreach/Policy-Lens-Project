"""The policy steward's scrub check (WA5): tokens and licensed text in every ref's history.

    git fetch origin "+refs/pull/*/head:refs/remotes/origin/pr/*"    # the PR refs too
    uv run python scripts/scrub_check.py

See policylens/scrub.py. It prints paths and rule names only, and never reads the holdout.
"""

import sys

from policylens import scrub

if __name__ == "__main__":
    sys.exit(scrub.main())
