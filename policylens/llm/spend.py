"""Spending on paid models: the cap per run, the local spend log, and the account's credit.

Every request the client sends is appended to `<cache root>/spend.jsonl` (git-ignored), with
the cost OpenRouter reports. The log is per machine; the account status from
`key_status()` covers everyone who uses the team's key. `scripts/llm_spend.py` prints both.
"""

import json
import math
import os
import threading
from collections import defaultdict
from pathlib import Path

import httpx

from policylens.llm import models

# Chat-template tokens a provider may add per message, on top of its content.
PROMPT_OVERHEAD_TOKENS = 64

# Each process may spend at most this much on paid models unless POLICYLENS_MAX_SPEND_USD
# says otherwise. A full pass of note generation is about $1, so a bulk run has to raise
# it on purpose.
DEFAULT_MAX_SPEND_USD = 0.50
KEY_URL = "https://openrouter.ai/api/v1/key"
# Fields of GET /api/v1/key worth keeping. Its "label" can echo part of the key, so it is
# never written down.
KEY_FIELDS = (
    "is_free_tier",
    "limit",
    "limit_remaining",
    "limit_reset",
    "usage",
    "usage_daily",
    "usage_weekly",
    "usage_monthly",
    "rate_limit",
)


def max_spend_from_env() -> float:
    raw = os.environ.get("POLICYLENS_MAX_SPEND_USD", "").strip()
    if not raw:
        return DEFAULT_MAX_SPEND_USD
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(
            f"POLICYLENS_MAX_SPEND_USD must be a number of dollars, not {raw!r}"
        ) from None
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"POLICYLENS_MAX_SPEND_USD must be finite and >= 0, not {raw!r}")
    return value


def worst_case_cost(model_id: str, messages: list[dict], max_tokens: int) -> float:
    """An upper bound on what one attempt can cost, at the pinned price ceiling.

    Byte-level tokenizers never make more tokens than bytes, so the request's UTF-8 length
    (plus template overhead) bounds the prompt, and max_tokens bounds the answer.
    """
    if models.is_free(model_id):
        return 0.0
    ceiling = models.ROUTING[model_id]["max_price"]
    request_bytes = len(json.dumps(messages, ensure_ascii=False).encode("utf-8"))
    prompt_tokens = request_bytes + PROMPT_OVERHEAD_TOKENS * len(messages)
    return (prompt_tokens * ceiling["prompt"] + max_tokens * ceiling["completion"]) / 1e6


class Budget:
    """What this process has committed to paid models, shared by every client in it.

    An attempt reserves its worst case before it is sent and settles to the real cost after,
    so concurrent requests can never jointly pass the cap. Thread-safe.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self.spent = 0.0

    def reserve(self, amount: float, cap: float) -> bool:
        with self._lock:
            if self.spent + amount > cap:
                return False
            self.spent += amount
            return True

    def settle(self, reserved: float, actual: float) -> None:
        with self._lock:
            self.spent += actual - reserved


PROCESS_BUDGET = Budget()


def cost_of(usage: dict, model_id: str) -> tuple[float, bool]:
    """(dollars, estimated) for one response.

    OpenRouter reports the cost in `usage.cost`. Without it, the tokens are charged at the
    pinned price ceiling; without tokens either, the cost is unknown (infinite), which ends
    the run's paid calls.
    """
    if models.is_free(model_id):
        return 0.0, False
    cost = usage.get("cost")
    if isinstance(cost, int | float) and not isinstance(cost, bool) and math.isfinite(cost):
        return max(float(cost), 0.0), False
    ceiling = models.ROUTING.get(model_id, {}).get("max_price", {})
    tokens_in, tokens_out = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if (
        isinstance(tokens_in, int)
        and isinstance(tokens_out, int)
        and {"prompt", "completion"} <= ceiling.keys()
    ):
        return (tokens_in * ceiling["prompt"] + tokens_out * ceiling["completion"]) / 1e6, True
    return math.inf, True


def append(ledger: Path, entry: dict) -> None:
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


def read(ledger: Path) -> list[dict]:
    """Every intact entry; a torn last line (a crash mid-write) is skipped."""
    try:
        lines = ledger.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    entries = []
    for line in lines:
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


def summarize(entries: list[dict]) -> dict:
    """Requests, tokens and dollars by model and by day. Unknown costs are counted apart."""

    def bucket():
        return {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost": 0.0,
                "unknown_cost": 0}  # fmt: skip

    by_model, by_day = defaultdict(bucket), defaultdict(bucket)
    for e in entries:
        for b in (by_model[e.get("model", "?")], by_day[str(e.get("ts", "?"))[:10]]):
            b["requests"] += 1
            b["prompt_tokens"] += e.get("prompt_tokens") or 0
            b["completion_tokens"] += e.get("completion_tokens") or 0
            if e.get("cost") is None:
                b["unknown_cost"] += 1
            else:
                b["cost"] += e["cost"]
    total = sum(b["cost"] for b in by_model.values())
    return {"total_cost": total, "by_model": dict(by_model), "by_day": dict(by_day)}


def key_status(api_key: str | None = None, *, transport: httpx.BaseTransport | None = None):
    """The account's credit and usage, from GET /api/v1/key. Costs nothing."""
    key = api_key or os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        raise RuntimeError("No OPENROUTER_API_KEY. Copy .env.example to .env and add your key.")
    with httpx.Client(transport=transport, timeout=60) as http:
        r = http.get(KEY_URL, headers={"Authorization": f"Bearer {key}"})
    r.raise_for_status()
    data = r.json().get("data", {})
    return {k: data[k] for k in KEY_FIELDS if k in data}
