"""OpenRouter chat client with a disk cache, retries and a rate limiter (task C5.6).

Use `generate()`. Every call goes through the cache first; only a miss reaches the
network. Set POLICYLENS_LLM_OFFLINE=1 to make a miss an error instead (CI, and any run
that must not spend requests). The API key is read from OPENROUTER_API_KEY (loaded from
.env by policylens.config) only when a request is actually sent, and never logged.

Paid models (D-023) need allow_paid=True and a price ceiling in models.ROUTING, and each
process stops sending paid requests once it has spent POLICYLENS_MAX_SPEND_USD. Every
request sent is logged to the spend log (policylens.llm.spend).

An answer cut off at its token limit is cached too, as truncated (D-046): replaying it
raises TruncatedError again with the same partial text, so a rerun takes the same retry
path the first run took, and a replay never needs the network.
"""

import logging
import math
import os
import random
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import httpx

from policylens import config  # noqa: F401  (loads .env)
from policylens.llm import models, spend
from policylens.llm.cache import DiskCache, cache_key

log = logging.getLogger(__name__)

API_URL = "https://openrouter.ai/api/v1/chat/completions"
HEADERS = {
    "HTTP-Referer": "https://github.com/OneTrickBreach/Policy-Lens-Project",
    "X-Title": "PolicyLens",
}
RETRY_STATUS = {408, 429, 500, 502, 503, 504, 520, 524, 529}
# Failures that may have reached a provider and been billed: a paid attempt that ends in
# one of these is charged its worst case. Rate limits and other 4xx are refused unbilled.
MAYBE_BILLED = {408, 500, 502, 503, 504, 520, 524, 529}


class LLMError(RuntimeError):
    pass


class CacheMiss(LLMError):
    pass


class PaidModelError(LLMError):
    pass


class SpendLimitError(PaidModelError):
    """This process has spent its cap on paid models (POLICYLENS_MAX_SPEND_USD)."""


class DailyLimitError(LLMError):
    """The account's free-model allowance for today is spent; retrying won't help."""


class TruncatedError(LLMError):
    """The model stopped at its token limit. The partial text is attached. The answer is
    cached as truncated, and a cache hit raises this again (`cached` is then True)."""

    def __init__(self, message: str, partial: str = "", cached: bool = False):
        super().__init__(message)
        self.partial, self.cached = partial, cached


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str  # the pinned ID we asked for
    model_served: str  # what OpenRouter says answered
    provider: str | None
    finish_reason: str | None
    usage: dict
    key: str  # cache key
    cached: bool


@dataclass
class RateLimiter:
    """At most `per_minute` requests in any 60 seconds, within this process."""

    per_minute: int = 20
    clock: object = time.monotonic
    sleep: object = time.sleep
    sent: deque = field(default_factory=deque)

    def wait(self) -> None:
        while True:
            now = self.clock()
            while self.sent and now - self.sent[0] >= 60:
                self.sent.popleft()
            if len(self.sent) < self.per_minute:
                self.sent.append(now)
                return
            self.sleep(60 - (now - self.sent[0]) + 0.05)


def _truncated_message(model_id: str) -> str:
    return f"{model_id} hit its token limit; raise max_tokens or lower reasoning"


class OpenRouterClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        cache: DiskCache | None = None,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 6,
        max_upstream_retries: int = 2,
        timeout: float = 180.0,
        per_minute: int = 20,
        sleep=time.sleep,
        clock=time.monotonic,
        offline: bool | None = None,
        max_spend_usd: float | None = None,
        ledger: Path | None = None,
        budget: spend.Budget | None = None,
    ):
        self._api_key = api_key
        self.cache = cache or DiskCache()
        self.max_spend_usd = spend.max_spend_from_env() if max_spend_usd is None else max_spend_usd
        # Shared by every client in the process unless a test passes its own.
        self.budget = spend.PROCESS_BUDGET if budget is None else budget
        self.spent = 0.0  # dollars this client was charged on paid models
        self.ledger = ledger or self.cache.root / "spend.jsonl"
        self.max_retries = max_retries
        self.max_upstream_retries = max_upstream_retries
        self.sleep = sleep
        self.limiter = RateLimiter(per_minute=per_minute, clock=clock, sleep=sleep)
        self.offline = offline
        self._http = httpx.Client(transport=transport, timeout=timeout)

    def __repr__(self) -> str:
        return f"OpenRouterClient(cache={self.cache.root!s}, offline={self._is_offline()})"

    def _is_offline(self) -> bool:
        if self.offline is not None:
            return self.offline
        return os.environ.get("POLICYLENS_LLM_OFFLINE", "") not in ("", "0")

    def _key(self) -> str:
        key = self._api_key or os.environ.get("OPENROUTER_API_KEY", "")
        if not key:
            raise LLMError("No OPENROUTER_API_KEY. Copy .env.example to .env and add your key.")
        return key

    def generate(
        self,
        messages: list[dict],
        *,
        prompt_version: str,
        role: str | None = None,
        model: str | None = None,
        sample_index: int = 0,
        temperature: float | None = None,
        max_tokens: int | None = None,
        seed: int | None = None,
        response_format: dict | None = None,
        reasoning: dict | None = None,
        criteria_hash: str | None = None,
        document_hashes: tuple[str, ...] | list[str] = (),
        allow_paid: bool = False,
    ) -> LLMResponse:
        """One chat completion, from the cache when possible.

        Name the model by `role` (a key of models.ROLES) or by a pinned `model` ID.
        `sample_index` separates repeated samples of the same request in the cache.
        """
        if (role is None) == (model is None):
            raise ValueError("pass exactly one of role= or model=")
        if role is not None and role not in models.ROLES:
            raise ValueError(f"unknown role {role!r}; the roles are {sorted(models.ROLES)}")
        model_id = models.ROLES[role] if role is not None else model
        if not model_id:
            raise ValueError("model= must be a pinned model ID")
        params = {
            k: v
            for k, v in {
                "temperature": None if temperature is None else float(temperature),
                "max_tokens": max_tokens,
                "seed": seed,
                "response_format": response_format,
                "reasoning": reasoning,
            }.items()
            if v is not None
        }
        key = cache_key(
            model=model_id,
            prompt_version=prompt_version,
            messages=messages,
            params=params,
            sample_index=sample_index,
            criteria_hash=criteria_hash,
            document_hashes=tuple(document_hashes),
        )
        hit = self.cache.get(key)
        if hit is not None and isinstance(hit.get("truncated"), dict):
            raise TruncatedError(_truncated_message(model_id), partial=hit["truncated"]
                                 .get("partial", ""), cached=True)  # fmt: skip
        if hit is not None:
            try:
                return LLMResponse(**hit["response"], key=key, cached=True)
            except (KeyError, TypeError):
                pass  # an entry from an older client, or a damaged one: treat it as a miss
        if self._is_offline():
            raise CacheMiss(
                f"No cached response for {model_id} ({prompt_version}, sample {sample_index}) "
                "and POLICYLENS_LLM_OFFLINE is set. Refresh the cache on the Track C machine."
            )
        # Only a request that is actually sent spends credit, so replaying a cached paid
        # response never needs allow_paid.
        body = {"model": model_id, "messages": messages, **params}
        if not models.is_free(model_id):
            if not allow_paid:
                raise PaidModelError(
                    f"{model_id} is a paid model and spends the team's shared credit. "
                    "Pass allow_paid=True only with the team's OK."
                )
            if model_id not in models.ROUTING:
                raise PaidModelError(
                    f"{model_id} has no price ceiling in models.ROUTING, so the team hasn't "
                    "approved paying for it. Record the decision first."
                )
            if max_tokens is None:
                raise PaidModelError(
                    f"A paid call to {model_id} must set max_tokens: it bounds the cost."
                )
            body["provider"] = models.ROUTING[model_id]
        request = {
            "model": model_id,
            "prompt_version": prompt_version,
            "sample_index": sample_index,
            "criteria_hash": criteria_hash,
            "document_hashes": sorted(document_hashes),
            "params": params,
            "messages": messages,
        }
        try:
            response = self._send(body, model_id, prompt_version)
        except TruncatedError as e:
            self.cache.put(key, {"request": request, "truncated": {"partial": e.partial},
                                 "created_at": datetime.now(UTC).isoformat()})  # fmt: skip
            raise
        self.cache.put(
            key,
            {"request": request, "response": response, "created_at": datetime.now(UTC).isoformat()},
        )
        return LLMResponse(**response, key=key, cached=False)

    def _send(self, body: dict, model_id: str, prompt_version: str) -> dict:
        headers = {**HEADERS, "Authorization": f"Bearer {self._key()}"}
        paid = not models.is_free(model_id)
        worst = spend.worst_case_cost(model_id, body["messages"], body["max_tokens"]) if paid else 0
        charge = partial(self._charge, model_id, prompt_version, worst)
        last, last_wait, upstream = "no attempt made", None, 0
        for attempt in range(self.max_retries + 1):
            if attempt:
                self.sleep(self._backoff(attempt, last_wait))
            last_wait = None
            if paid:
                self._reserve(worst)  # before every attempt: a retry can cost too
            self.limiter.wait()
            try:
                r = self._http.post(API_URL, json=body, headers=headers)
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                charge(type(e).__name__, {}, (0.0, False), sent=False)  # never left this machine
                last = type(e).__name__
                log.warning("OpenRouter %s on %s, attempt %d", last, model_id, attempt + 1)
                continue
            except httpx.TransportError as e:
                # It may have reached a provider, which bills a request its client abandons.
                charge(type(e).__name__, {}, (worst, True))
                last = type(e).__name__
                log.warning("OpenRouter %s on %s, attempt %d", last, model_id, attempt + 1)
                continue
            data = _json(r)
            error = data.get("error") if isinstance(data, dict) else None
            status = r.status_code if r.status_code != 200 or not error else _code(error)
            if status == 200:
                kind, parsed = _parse(data, model_id)
                usage = data.get("usage") if isinstance(data, dict) else None
                charge(
                    kind, data, spend.cost_of(usage if isinstance(usage, dict) else {}, model_id)
                )
                if kind == "ok":
                    return parsed
                if kind == "truncated":
                    raise TruncatedError(_truncated_message(model_id), partial=parsed)
                if kind == "refused":
                    raise LLMError(f"{model_id} stopped with finish_reason {parsed!r}")
                last = "an empty completion"
                continue
            charge(
                f"http_{status}", data, (worst, True) if status in MAYBE_BILLED else (0.0, False)
            )
            message = _message(error) or r.text[:300]
            if status == 429 and "per-day" in message.lower():
                raise DailyLimitError(f"{model_id}: daily free-model limit reached ({message})")
            if status not in RETRY_STATUS:
                raise LLMError(f"OpenRouter returned {status} for {model_id}: {message}")
            if status == 429 and "upstream" in message.lower():
                upstream += 1
                if upstream > self.max_upstream_retries:
                    raise LLMError(
                        f"{model_id} is rate-limited upstream (a pool shared by every OpenRouter "
                        f"user); gave up after {upstream} tries. Try later or a paid endpoint."
                    )
            last = f"HTTP {status}: {message}"
            last_wait = _retry_after(r)
            log.warning("OpenRouter %s on %s, attempt %d", last, model_id, attempt + 1)
        raise LLMError(f"{model_id} failed after {self.max_retries + 1} attempts; last: {last}")

    def _reserve(self, worst: float) -> None:
        if self.budget.reserve(worst, self.max_spend_usd):
            return
        spent = self.budget.spent
        spent = "an unknown amount" if math.isinf(spent) else f"${spent:.4f}"
        raise SpendLimitError(
            f"This process has committed {spent} to paid models; another attempt (up to "
            f"${worst:.4f}) would pass its cap of ${self.max_spend_usd:.2f} "
            "(POLICYLENS_MAX_SPEND_USD). Raise it only with the team's OK; "
            "scripts/llm_spend.py shows what the account has left."
        )

    def _charge(
        self,
        model_id: str,
        prompt_version: str,
        reserved: float,
        outcome: str,
        data,
        cost: tuple[float, bool],
        *,
        sent: bool = True,
    ) -> None:
        """Settle one attempt against the budget and, if it was sent, log it.

        Every attempt that reached the network is logged, free or paid, including errors and
        truncated, refused or empty answers: providers bill those too. A cost of None in
        the log means unknown; it stops this process's paid calls.
        """
        dollars, estimated = cost
        if not models.is_free(model_id):
            self.budget.settle(reserved, dollars)
            self.spent += dollars
        if not sent:
            return
        data = data if isinstance(data, dict) else {}
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        details = usage.get("completion_tokens_details") or {}
        spend.append(
            self.ledger,
            {
                "ts": datetime.now(UTC).isoformat(),
                "model": model_id,
                "model_served": data.get("model"),
                "provider": data.get("provider"),
                "prompt_version": prompt_version,
                "outcome": outcome,
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "reasoning_tokens": details.get("reasoning_tokens"),
                "cost": None if math.isinf(dollars) else dollars,
                "cost_estimated": estimated,
            },
        )
        if math.isinf(dollars):
            log.warning("%s answered without usage; no more paid calls this process", model_id)

    @staticmethod
    def _backoff(attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(max(retry_after, 0.0), 120.0)
        return min(2.0 * 2 ** (attempt - 1), 60.0) + random.uniform(0, 1)


def _json(r: httpx.Response):
    try:
        return r.json()
    except ValueError:
        return {}


def _code(error) -> int:
    try:
        return int(error.get("code"))
    except (AttributeError, TypeError, ValueError):
        return 500


def _message(error) -> str:
    """OpenRouter's message, plus the upstream provider's own words when it gives them."""
    if not isinstance(error, dict):
        return ""
    raw = (error.get("metadata") or {}).get("raw")
    message = str(error.get("message", ""))
    return f"{message} ({raw})" if raw else message


def _retry_after(r: httpx.Response) -> float | None:
    value = r.headers.get("retry-after")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def _parse(data: dict, model_id: str) -> tuple[str, object]:
    """("ok", response), ("truncated", partial text), ("refused", finish reason), or
    ("empty", None). Only "empty" is worth retrying: the others are deterministic."""
    try:
        choice = data["choices"][0]
        content = choice["message"].get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        return "empty", None
    if isinstance(content, list):  # content parts: [{"type": "text", "text": ...}, ...]
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    text = content if isinstance(content, str) else ""
    finish = choice.get("finish_reason")
    if finish == "length":
        return "truncated", text
    if finish in ("content_filter", "error"):
        return "refused", finish
    if not text.strip():
        return "empty", None
    return "ok", {
        "text": text,
        "model": model_id,
        "model_served": data.get("model", model_id),
        "provider": data.get("provider"),
        "finish_reason": finish,
        "usage": data.get("usage") or {},
    }


_default: OpenRouterClient | None = None


def default_client() -> OpenRouterClient:
    global _default
    if _default is None:
        _default = OpenRouterClient()
    return _default


def generate(messages: list[dict], **kwargs) -> LLMResponse:
    """`OpenRouterClient.generate` on a shared default client. See its docstring."""
    return default_client().generate(messages, **kwargs)
