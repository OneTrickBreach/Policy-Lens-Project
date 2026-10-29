"""What the team's OpenRouter account has left, and what this machine has spent (D-023).

One key-status request ($0), plus a summary of this machine's spend log. Run it before and
after any paid batch.

    uv run python scripts/llm_spend.py
"""

import json

from policylens.llm import spend
from policylens.llm.cache import DiskCache


def main() -> None:
    ledger = DiskCache().root / "spend.jsonl"
    summary = spend.summarize(spend.read(ledger))
    out = {
        "account": spend.key_status(),
        "this_machine": {"ledger": str(ledger), **summary},
        "cap_per_process_usd": spend.max_spend_from_env(),
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
