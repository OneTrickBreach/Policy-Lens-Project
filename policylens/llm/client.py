"""OpenRouter chat client with a disk cache, retries and a rate limiter (task C5.6).

Use `generate()`. Every call goes through the cache first; only a miss reaches the
network. Set POLICYLENS_LLM_OFFLINE=1 to make a miss an error instead (CI, and any run
that must not spend requests). The API key is read from OPENROUTER_API_KEY (loaded from
.env by policylens.config) only when a request is actually sent, and never logged.
"""

import logging
import os
import random
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx

from policylens import config  # noqa: F401  (loads .env)
from policylens.llm import models
from policylens.llm.cache import DiskCache, cache_key

log = logging.getLogger(__name__)

API_URL = "https://openrouter.ai/api/v1/chat/completions"
HEADERS = {
    "HTTP-Referer": "https://github.com/OneTrickBreach/Policy-Lens-Project",
    "X-Title": "PolicyLens",
}
RETRY_STATUS = {408, 429, 500, 502, 503, 504, 520, 524, 529}


class LLMError(RuntimeError):
    pass


class CacheMiss(LLMError):
    pass


class PaidModelError(LLMError):
    pass


class DailyLimitError(LLMError):
    """The account's free-model allowance for today is spent; retrying won't help."""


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


class OpenRouterClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        cache: DiskCache | None = None,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 6,
        timeout: float = 180.0,
        per_minute: int = 20,
        sleep=time.sleep,
        offline: bool | None = None,
    ):
        self._api_key = api_key
        self.cache = cache or DiskCache()
        self.max_retries = max_retries
        self.sleep = sleep
        self.limiter = RateLimiter(per_minute=per_minute, sleep=sleep)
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
        model_id = models.ROLES[role] if role else model
        if not models.is_free(model_id) and not allow_paid:
            raise PaidModelError(
                f"{model_id} is a paid model and spends the team's shared credit. "
                "Pass allow_paid=True only with the team's OK."
            )
        params = {
            k: v
            for k, v in {
                "temperature": temperature,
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
        if hit is not None:
            return LLMResponse(**hit["response"], key=key, cached=True)
        if self._is_offline():
            raise CacheMiss(
                f"No cached response for {model_id} ({prompt_version}, sample {sample_index}) "
                "and POLICYLENS_LLM_OFFLINE is set. Refresh the cache on the Track C machine."
            )
        response = self._send({"model": model_id, "messages": messages, **params}, model_id)
        self.cache.put(
            key,
            {
                "request": {
                    "model": model_id,
                    "prompt_version": prompt_version,
                    "sample_index": sample_index,
                    "criteria_hash": criteria_hash,
                    "document_hashes": sorted(document_hashes),
                    "params": params,
                    "messages": messages,
                },
                "response": response,
                "created_at": datetime.now(UTC).isoformat(),
            },
        )
        return LLMResponse(**response, key=key, cached=False)

    def _send(self, body: dict, model_id: str) -> dict:
        headers = {**HEADERS, "Authorization": f"Bearer {self._key()}"}
        last, last_wait = "no attempt made", None
        for attempt in range(self.max_retries + 1):
            if attempt:
                self.sleep(self._backoff(attempt, last_wait))
            last_wait = None
            self.limiter.wait()
            try:
                r = self._http.post(API_URL, json=body, headers=headers)
            except httpx.TransportError as e:
                last = f"{type(e).__name__}"
                log.warning("OpenRouter %s on %s, attempt %d", last, model_id, attempt + 1)
                continue
            data = _json(r)
            error = data.get("error") if isinstance(data, dict) else None
            status = r.status_code if r.status_code != 200 or not error else _code(error)
            if status == 200:
                parsed = _parse(data, model_id)
                if parsed is not None:
                    return parsed
                last = "an empty completion"
                continue
            message = _message(error) or r.text[:300]
            if status == 429 and "per-day" in message.lower():
                raise DailyLimitError(f"{model_id}: daily free-model limit reached ({message})")
            if status not in RETRY_STATUS:
                raise LLMError(f"OpenRouter returned {status} for {model_id}: {message}")
            last = f"HTTP {status}: {message}"
            last_wait = _retry_after(r)
            log.warning("OpenRouter %s on %s, attempt %d", last, model_id, attempt + 1)
        raise LLMError(f"{model_id} failed after {self.max_retries + 1} attempts; last: {last}")

    @staticmethod
    def _backoff(attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, 120.0)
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


def _parse(data: dict, model_id: str) -> dict | None:
    try:
        choice = data["choices"][0]
        text = choice["message"].get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        return None
    if not text.strip():
        return None
    return {
        "text": text,
        "model": model_id,
        "model_served": data.get("model", model_id),
        "provider": data.get("provider"),
        "finish_reason": choice.get("finish_reason"),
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
