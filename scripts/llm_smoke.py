"""Smoke-test the pinned models and record the account's real limits (task C5.6).

By default, sends one tiny synthetic prompt per free role and one key-status request, all
$0; paid roles are skipped. With --paid, it instead sends one prompt per approved paid role
(those with a price ceiling in models.ROUTING, D-023), capped at $0.01 for the run, and
reads the account before and after. Results go to evals/results/env/.

    uv run python scripts/llm_smoke.py [--paid]
"""

import json
import sys
import time
from datetime import date

from policylens.config import RESULTS_DIR
from policylens.llm import OpenRouterClient, models
from policylens.llm.spend import key_status

PROMPT = [{"role": "user", "content": "Reply with exactly one word: ready"}]
PAID_RUN_CAP_USD = 0.01


def main(paid: bool) -> None:
    today = date.today().isoformat()
    client = OpenRouterClient(max_spend_usd=PAID_RUN_CAP_USD if paid else 0.0)
    out = {"date": today, "account": key_status(), "models": {}}
    for role, model_id in models.ROLES.items():
        if paid != (not models.is_free(model_id)):
            if not paid:
                out["models"][role] = {"model": model_id, "skipped": "paid"}
            continue
        if paid and model_id not in models.ROUTING:
            out["models"][role] = {"model": model_id, "skipped": "paying for it not decided"}
            continue
        start = time.perf_counter()
        try:
            r = client.generate(
                PROMPT,
                role=role,
                prompt_version=f"smoke-{today}",
                max_tokens=64 if paid else None,  # bounds a paid answer's cost
                allow_paid=paid,
            )
        except Exception as e:  # record the failure and keep going
            out["models"][role] = {"model": model_id, "error": f"{type(e).__name__}: {e}"}
            continue
        out["models"][role] = {
            "model": model_id,
            "model_served": r.model_served,
            "provider": r.provider,
            "reply": r.text.strip()[:80],
            "finish_reason": r.finish_reason,
            "usage": r.usage,
            "seconds": round(time.perf_counter() - start, 2),
            "cached": r.cached,
        }
    if paid:
        out["account_after"] = key_status()
        out["spent_this_run_usd"] = client.spent
    path = RESULTS_DIR / "env" / f"{today}-llm-smoke{'-paid' if paid else ''}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main(paid="--paid" in sys.argv[1:])
