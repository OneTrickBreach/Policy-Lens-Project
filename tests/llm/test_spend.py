"""Paid calls are capped, priced and logged (D-023). Fake transport: no network, no credit."""

import json
import math

import httpx
import pytest

from policylens.llm import (
    LLMError,
    OpenRouterClient,
    PaidModelError,
    SpendLimitError,
    models,
    spend,
)
from policylens.llm.cache import DiskCache
from tests.llm.test_client import FAKE_KEY, MSGS, Server, completion

PAID = models.GENERATOR


@pytest.fixture
def make(tmp_path):
    def build(*script, max_spend_usd=0.50, budget=None, **kwargs):
        server = Server(*script)
        now = [0.0]  # a fake clock, so the rate limiter's waits take no real time

        def sleep(seconds):
            now[0] += max(seconds, 0.0)

        client = OpenRouterClient(
            api_key=FAKE_KEY,
            cache=DiskCache(tmp_path / "llm"),
            transport=httpx.MockTransport(server),
            sleep=sleep,
            clock=lambda: now[0],
            offline=False,
            max_spend_usd=max_spend_usd,
            budget=budget or spend.Budget(),  # never the real process budget
            **kwargs,
        )
        return client, server

    return build


def paid(client, version="v1", max_tokens=16):
    return client.generate(
        MSGS, role="generator", prompt_version=version, allow_paid=True, max_tokens=max_tokens
    )


WORST = spend.worst_case_cost(PAID, MSGS, 16)  # about $0.00003 per attempt


def sent(server, i=-1) -> dict:
    return json.loads(server.requests[i].content)


def test_a_paid_request_carries_the_price_ceiling_and_a_free_one_does_not(make):
    client, server = make((200, completion(model=PAID, cost=0.0001)))
    paid(client)
    routing = sent(server)["provider"]
    assert routing == models.ROUTING[PAID]
    assert routing["max_price"] == {"prompt": 0.20, "completion": 0.40}
    assert "fp4" not in routing["quantizations"]
    client.generate(MSGS, role="extraction_fast", prompt_version="v1")
    assert "provider" not in sent(server)


def test_a_paid_model_without_a_price_ceiling_is_refused(make):
    client, server = make((200, completion(model=models.EXTRACTION, cost=0.01)))
    with pytest.raises(PaidModelError, match="ROUTING"):
        client.generate(MSGS, role="extraction", prompt_version="v1", allow_paid=True)
    with pytest.raises(PaidModelError, match="ROUTING"):
        client.generate(MSGS, model=models.EXTRACTION, prompt_version="v1", allow_paid=True)
    assert server.requests == []


def test_the_run_stops_once_it_has_spent_its_cap(make):
    client, server = make((200, completion(model=PAID, cost=0.0006)), max_spend_usd=0.001)
    paid(client, "v1")
    paid(client, "v2")  # $0.0006 spent so far: under the cap
    with pytest.raises(SpendLimitError, match=r"\$0\.0012"):
        paid(client, "v3")
    assert len(server.requests) == 2
    assert client.spent == pytest.approx(0.0012)


def test_the_cap_never_blocks_free_models_or_cached_replays(make):
    client, server = make((200, completion(model=PAID, cost=0.0006)), max_spend_usd=0.0005)
    paid(client)
    assert paid(client).cached  # over the cap now, but a replay sends nothing
    client.generate(MSGS, role="extraction_fast", prompt_version="v1")
    with pytest.raises(SpendLimitError):
        paid(client, "v2")
    assert len(server.requests) == 2


def test_a_zero_cap_refuses_every_paid_request(make):
    client, server = make((200, completion(model=PAID, cost=0.0001)), max_spend_usd=0)
    with pytest.raises(SpendLimitError):
        paid(client)
    assert server.requests == []


def test_a_retry_is_checked_against_the_cap_too(make):
    empty = completion(text=" ", model=PAID, cost=0.002)  # billed, then retried
    client, server = make((200, empty), max_spend_usd=0.001)
    with pytest.raises(SpendLimitError):
        paid(client)
    assert len(server.requests) == 1


def test_a_truncated_paid_answer_is_still_charged(make):
    cut = completion(text='{"notes": [', model=PAID, cost=0.0007)
    cut["choices"][0]["finish_reason"] = "length"
    client, _ = make((200, cut), max_spend_usd=0.0005)
    with pytest.raises(Exception, match="token limit"):
        paid(client)
    assert client.spent == pytest.approx(0.0007)
    with pytest.raises(SpendLimitError):
        paid(client, "v2")


def test_a_missing_cost_is_charged_at_the_ceiling(make):
    no_cost = completion(model=PAID)  # 9 prompt and 1 completion tokens, no usage.cost
    client, _ = make((200, no_cost))
    paid(client)
    assert client.spent == pytest.approx((9 * 0.20 + 1 * 0.40) / 1e6)
    [entry] = spend.read(client.ledger)
    assert entry["cost_estimated"] is True


def test_a_paid_answer_without_usage_ends_the_runs_paid_calls(make):
    no_usage = completion(model=PAID)
    del no_usage["usage"]
    client, server = make((200, no_usage))
    paid(client)
    assert math.isinf(client.spent)
    with pytest.raises(SpendLimitError, match="unknown amount"):
        paid(client, "v2")
    [entry] = spend.read(client.ledger)
    assert entry["cost"] is None
    assert len(server.requests) == 1


def test_every_request_sent_is_logged_and_replays_are_not(make):
    client, _ = make(
        (200, completion(model=PAID, cost=0.0003)),
        (200, completion()),
    )
    paid(client)
    paid(client)  # cached
    client.generate(MSGS, role="extraction_fast", prompt_version="v1")
    entries = spend.read(client.ledger)
    assert [(e["model"], e["cost"], e["outcome"]) for e in entries] == [
        (PAID, 0.0003, "ok"),
        (models.EXTRACTION_FAST, 0.0, "ok"),
    ]
    assert entries[0]["prompt_version"] == "v1" and entries[0]["prompt_tokens"] == 9
    assert "messages" not in entries[0] and FAKE_KEY not in client.ledger.read_text()


def test_a_non_dict_200_body_is_logged_without_crashing(make):
    client, _ = make((200, ["not", "an", "object"]), (200, completion()), max_retries=1)
    assert client.generate(MSGS, role="extraction_fast", prompt_version="v1").text == "ready"
    assert len(spend.read(client.ledger)) == 2


@pytest.mark.parametrize(
    ("raw", "expected"), [("", 0.50), ("2", 2.0), (" 0.25 ", 0.25), ("0", 0.0)]
)
def test_the_cap_comes_from_the_environment(monkeypatch, raw, expected):
    monkeypatch.setenv("POLICYLENS_MAX_SPEND_USD", raw)
    assert spend.max_spend_from_env() == expected


@pytest.mark.parametrize("raw", ["lots", "-1", "inf", "nan"])
def test_a_bad_cap_is_an_error_not_a_default(monkeypatch, raw):
    monkeypatch.setenv("POLICYLENS_MAX_SPEND_USD", raw)
    with pytest.raises(ValueError, match="POLICYLENS_MAX_SPEND_USD"):
        spend.max_spend_from_env()


def test_the_log_skips_a_torn_line_and_sums_by_model_and_day(tmp_path):
    ledger = tmp_path / "spend.jsonl"
    spend.append(ledger, {"ts": "2026-10-28T10:00:00", "model": PAID, "cost": 0.25,
                          "prompt_tokens": 100, "completion_tokens": 50})  # fmt: skip
    spend.append(ledger, {"ts": "2026-10-29T09:00:00", "model": PAID, "cost": None})
    with ledger.open("a", encoding="utf-8") as f:
        f.write('{"ts": "2026-10-29T09:01')  # a crash mid-write
    summary = spend.summarize(spend.read(ledger))
    assert summary["total_cost"] == 0.25
    assert summary["by_model"][PAID]["requests"] == 2
    assert summary["by_model"][PAID]["unknown_cost"] == 1
    assert summary["by_day"]["2026-10-28"]["prompt_tokens"] == 100


def test_the_account_status_never_keeps_the_key_label():
    body = {
        "data": {"label": "sk-or-v1-abc...", "usage": 0.01, "limit": 10, "limit_remaining": 9.99}
    }
    status = spend.key_status(
        FAKE_KEY, transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body))
    )
    assert status == {"usage": 0.01, "limit": 10, "limit_remaining": 9.99}


# ---- Found by the independent review (Oct 28) ---------------------------------------------


def test_a_timed_out_paid_attempt_is_charged_its_worst_case(make):
    # The reviewer's case: 10 calls that time out sent 70 paid requests at a recorded $0.
    client, server = make(httpx.ReadTimeout("no answer"), max_spend_usd=0.001)
    for i in range(10):
        with pytest.raises((SpendLimitError, LLMError)):
            paid(client, f"v{i}")
    assert 0.001 / WORST - 1 <= len(server.requests) <= 0.001 / WORST  # held to the attempt
    assert client.budget.spent <= 0.001
    entries = spend.read(client.ledger)
    assert len(entries) == len(server.requests)
    assert all(e["outcome"] == "ReadTimeout" and e["cost_estimated"] for e in entries)


@pytest.mark.parametrize(
    "reply",
    [
        (524, {"error": {"code": 524, "message": "provider timed out"}}),
        (200, {"error": {"code": 502, "message": "upstream failed mid-answer"}}),
    ],
)
def test_a_server_error_after_sending_is_charged_its_worst_case(make, reply):
    client, server = make(reply, (200, completion(model=PAID, cost=0.0001)))
    paid(client)
    assert client.spent == pytest.approx(WORST + 0.0001)
    assert [e["outcome"] for e in spend.read(client.ledger)][0].startswith("http_")


@pytest.mark.parametrize(
    "reply",
    [
        (429, {"error": {"code": 429, "message": "slow down"}}),
        (400, {"error": {"code": 400, "message": "bad request"}}),
    ],
)
def test_a_refused_request_costs_nothing_but_is_logged(make, reply):
    client, _ = make(reply, (200, completion(model=PAID, cost=0.0001)), max_retries=1)
    if reply[0] == 429:
        paid(client)  # retried, then answered
    else:
        with pytest.raises(LLMError, match="400"):
            paid(client)  # fails at once
    assert client.spent == pytest.approx(0.0001 if reply[0] == 429 else 0.0)
    assert spend.read(client.ledger)[0]["cost"] == 0.0


def test_a_connection_that_never_opened_is_neither_charged_nor_logged(make):
    client, _ = make(httpx.ConnectError("refused"), (200, completion(model=PAID, cost=0.0001)))
    paid(client)
    assert client.spent == pytest.approx(0.0001)
    assert len(spend.read(client.ledger)) == 1


def test_the_cap_is_shared_by_every_client_in_the_process(make):
    # A real answer never costs more than its worst case, so the fakes cost exactly that.
    budget, cap = spend.Budget(), WORST * 5.5
    answer = (200, completion(model=PAID, cost=WORST))
    one, _ = make(answer, max_spend_usd=cap, budget=budget)
    two, _ = make(answer, max_spend_usd=cap, budget=budget)
    sent = 0
    with pytest.raises(SpendLimitError):
        for i in range(10):
            paid(one if i % 2 else two, f"v{i}")
            sent += 1
    assert sent == 5  # across both clients, not 5 each
    assert budget.spent <= cap


def test_a_paid_call_must_bound_its_answer(make):
    client, server = make((200, completion(model=PAID, cost=0.0001)))
    with pytest.raises(PaidModelError, match="max_tokens"):
        client.generate(MSGS, role="generator", prompt_version="v1", allow_paid=True)
    assert server.requests == []


def test_an_attempt_whose_worst_case_would_pass_the_cap_is_never_sent(make):
    client, server = make((200, completion(model=PAID, cost=0.0)), max_spend_usd=WORST * 0.99)
    with pytest.raises(SpendLimitError):
        paid(client)
    assert server.requests == []


def test_concurrent_reservations_never_pass_the_cap():
    import threading

    budget, cap, granted = spend.Budget(), 1.0, []  # 1/64 adds up exactly in binary
    lock = threading.Lock()

    def worker():
        for _ in range(200):
            if budget.reserve(1 / 64, cap):
                with lock:
                    granted.append(1)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(granted) == 64 and budget.spent == 1.0


def test_free_calls_still_work_after_the_paid_budget_is_spent(make):
    no_usage = completion(model=PAID)
    del no_usage["usage"]
    client, _ = make((200, no_usage), (200, completion()))
    paid(client)  # unknown cost: the budget is now infinite
    assert math.isinf(client.budget.spent)
    assert client.generate(MSGS, role="extraction_fast", prompt_version="v1").text == "ready"


def test_the_worst_case_bounds_tokens_by_bytes():
    msgs = [{"role": "user", "content": "é" * 100}]  # 200 UTF-8 bytes
    ceiling = models.ROUTING[PAID]["max_price"]
    expected = ((len('[{"role": "user", "content": "') + 200 + 3) + 64) * ceiling["prompt"]
    assert spend.worst_case_cost(PAID, msgs, 0) == pytest.approx(expected / 1e6)
    assert spend.worst_case_cost(models.EXTRACTION_FAST, msgs, 1000) == 0.0
