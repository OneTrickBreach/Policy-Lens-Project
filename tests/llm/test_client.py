"""The OpenRouter client against a fake transport: no network, no key, no credit spent."""

import json

import httpx
import pytest

from policylens.llm import (
    CacheMiss,
    DailyLimitError,
    LLMError,
    OpenRouterClient,
    PaidModelError,
    models,
)
from policylens.llm.cache import DiskCache

FAKE_KEY = "test-key-" + "0" * 8
MSGS = [{"role": "user", "content": "Reply with one word: ready"}]


def completion(text="ready", model="google/gemma-4-31b-it:free"):
    return {
        "model": model,
        "provider": "Google AI Studio",
        "choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 9, "completion_tokens": 1},
    }


class Server:
    """Plays back a script of responses and records every request."""

    def __init__(self, *script):
        self.script = list(script)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        status, body, headers = item if len(item) == 3 else (*item, {})
        return httpx.Response(status, json=body, headers=headers)


@pytest.fixture
def make(tmp_path):
    def build(*script, **kwargs):
        server = Server(*script)
        sleeps: list[float] = []
        client = OpenRouterClient(
            api_key=kwargs.pop("api_key", FAKE_KEY),
            cache=DiskCache(tmp_path / "llm"),
            transport=httpx.MockTransport(server),
            sleep=sleeps.append,
            offline=kwargs.pop("offline", False),
            **kwargs,
        )
        return client, server, sleeps

    return build


def test_a_completion_is_returned_and_cached(make):
    client, server, _ = make((200, completion()))
    first = client.generate(MSGS, role="generator", prompt_version="v1")
    again = client.generate(MSGS, role="generator", prompt_version="v1")
    assert (first.text, first.cached, again.cached) == ("ready", False, True)
    assert again.text == first.text and again.key == first.key
    assert len(server.requests) == 1
    sent = json.loads(server.requests[0].content)
    assert sent["model"] == models.GENERATOR and sent["messages"] == MSGS
    assert server.requests[0].headers["authorization"] == f"Bearer {FAKE_KEY}"


@pytest.mark.parametrize(
    "change",
    [
        {"sample_index": 1},
        {"prompt_version": "v2"},
        {"temperature": 0.7},
        {"criteria_hash": "abc"},
        {"document_hashes": ["d1"]},
        {"messages": [{"role": "user", "content": "Reply with one word: go"}]},
    ],
)
def test_anything_that_changes_the_request_changes_the_cache_key(make, change):
    client, server, _ = make((200, completion()))
    base = {"messages": MSGS, "role": "generator", "prompt_version": "v1"}
    client.generate(**base)
    client.generate(**(base | change))
    assert len(server.requests) == 2


def test_offline_mode_serves_hits_and_refuses_misses(make, tmp_path):
    online, _, _ = make((200, completion()))
    online.generate(MSGS, role="generator", prompt_version="v1")
    offline = OpenRouterClient(cache=DiskCache(tmp_path / "llm"), offline=True)
    assert offline.generate(MSGS, role="generator", prompt_version="v1").cached
    with pytest.raises(CacheMiss, match="Refresh the cache"):
        offline.generate(MSGS, role="generator", prompt_version="v2")


def test_rate_limits_and_server_errors_are_retried(make):
    client, server, sleeps = make(
        (429, {"error": {"code": 429, "message": "Rate limit exceeded"}}, {"retry-after": "7"}),
        (503, {"error": {"code": 503, "message": "Provider unavailable"}}),
        httpx.ConnectError("reset"),
        (200, completion()),
    )
    assert client.generate(MSGS, role="generator", prompt_version="v1").text == "ready"
    assert len(server.requests) == 4
    assert sleeps[0] == 7.0  # honors Retry-After
    assert len(sleeps) == 3


def test_an_error_inside_a_200_and_an_empty_completion_are_retried(make):
    client, server, _ = make(
        (200, {"error": {"code": 502, "message": "upstream failed"}}),
        (200, completion(text="  ")),
        (200, completion()),
    )
    assert client.generate(MSGS, role="judge", prompt_version="v1").text == "ready"
    assert len(server.requests) == 3


def test_it_gives_up_after_max_retries(make):
    client, server, _ = make((503, {"error": {"code": 503, "message": "down"}}), max_retries=2)
    with pytest.raises(LLMError, match="after 3 attempts"):
        client.generate(MSGS, role="generator", prompt_version="v1")
    assert len(server.requests) == 3


def test_errors_carry_the_upstream_providers_own_words(make):
    raw = "google/gemma-4-31b-it:free is temporarily rate-limited upstream."
    error = {"code": 429, "message": "Provider returned error", "metadata": {"raw": raw}}
    client, _, _ = make((429, {"error": error}), max_retries=0)
    with pytest.raises(LLMError, match="rate-limited upstream"):
        client.generate(MSGS, role="generator", prompt_version="v1")


def test_the_daily_limit_is_not_retried(make):
    message = "Rate limit exceeded: free-models-per-day. Add credits to unlock more."
    client, server, _ = make((429, {"error": {"code": 429, "message": message}}))
    with pytest.raises(DailyLimitError):
        client.generate(MSGS, role="generator", prompt_version="v1")
    assert len(server.requests) == 1


def test_a_bad_request_fails_at_once_without_leaking_the_key(make):
    client, server, _ = make((400, {"error": {"code": 400, "message": "bad model"}}))
    with pytest.raises(LLMError, match="400") as err:
        client.generate(MSGS, role="generator", prompt_version="v1")
    assert FAKE_KEY not in str(err.value) and FAKE_KEY not in repr(client)
    assert len(server.requests) == 1


def test_paid_models_need_an_explicit_ok(make):
    client, server, _ = make((200, completion(model=models.EXTRACTION)))
    with pytest.raises(PaidModelError):
        client.generate(MSGS, role="extraction", prompt_version="v1")
    assert server.requests == []
    assert client.generate(MSGS, role="extraction", prompt_version="v1", allow_paid=True).text


def test_no_key_is_an_error_only_when_a_request_must_be_sent(make, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    client, _, _ = make((200, completion()), api_key=None)
    with pytest.raises(LLMError, match=".env"):
        client.generate(MSGS, role="generator", prompt_version="v1")


def test_role_or_model_but_not_both(make):
    client, _, _ = make((200, completion()))
    with pytest.raises(ValueError):
        client.generate(MSGS, prompt_version="v1")
    with pytest.raises(ValueError):
        client.generate(MSGS, role="judge", model=models.JUDGE, prompt_version="v1")
    assert client.generate(MSGS, model=models.JUDGE, prompt_version="v1").model == models.JUDGE


def test_a_corrupt_cache_entry_is_a_miss(make, tmp_path):
    client, server, _ = make((200, completion()))
    key = client.generate(MSGS, role="generator", prompt_version="v1").key
    client.cache.path(key).write_text("{ torn", encoding="utf-8")
    assert not client.generate(MSGS, role="generator", prompt_version="v1").cached
    assert len(server.requests) == 2
