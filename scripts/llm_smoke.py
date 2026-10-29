"""Smoke-test the pinned free models and record the account's real limits (task C5.6).

Sends one tiny synthetic prompt per free role and one key-status request: five requests
in all, $0. The paid extraction model is skipped. Results go to evals/results/env/.

    uv run python scripts/llm_smoke.py
"""

import json
import os
import time
from datetime import date

import httpx

from policylens.config import RESULTS_DIR
from policylens.llm import generate, models

PROMPT = [{"role": "user", "content": "Reply with exactly one word: ready"}]
# Fields of GET /api/v1/key worth keeping. Its "label" can echo part of the key, so it is
# never written down.
KEY_FIELDS = ("is_free_tier", "limit", "limit_remaining", "limit_reset", "usage", "rate_limit")


def key_status() -> dict:
    r = httpx.get(
        "https://openrouter.ai/api/v1/key",
        headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"},
        timeout=60,
    )
    r.raise_for_status()
    data = r.json().get("data", {})
    return {k: data[k] for k in KEY_FIELDS if k in data}


def main() -> None:
    today = date.today().isoformat()
    out = {"date": today, "account": key_status(), "models": {}}
    for role, model_id in models.ROLES.items():
        if not models.is_free(model_id):
            out["models"][role] = {"model": model_id, "skipped": "paid"}
            continue
        start = time.perf_counter()
        try:
            r = generate(PROMPT, role=role, prompt_version=f"smoke-{today}")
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
    path = RESULTS_DIR / "env" / f"{today}-llm-smoke.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
