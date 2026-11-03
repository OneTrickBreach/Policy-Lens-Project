# LLM client (C5.6)

`policylens/llm/` is the only way any track calls an LLM (PLAN.md §10.2, D-017).

```python
from policylens.llm import generate

r = generate(
    [{"role": "user", "content": prompt}],
    role="generator",           # or model="<pinned ID>"; roles are in policylens/llm/models.py
    prompt_version="notes-v1",  # bump it whenever the prompt template changes
    sample_index=0,             # 0, 1, 2 for the three extraction samples
    document_hashes=[d.sha256 for d in case.documents],
    allow_paid=True,            # the generator is paid (D-023); free roles don't need it
)
r.text, r.cached, r.model_served, r.usage
```

- **Cache first.** Every response is stored under `.cache/llm/`. The key is the SHA-256 of the model ID, prompt version, criterion-set hash, document hashes and sample index (§10.2), plus a hash of the exact messages and parameters. So an edited prompt never returns a stale answer, even if its version wasn't bumped.
- **Offline mode.** `POLICYLENS_LLM_OFFLINE=1` makes a cache miss raise `CacheMiss` instead of sending a request. CI uses it; so should any run that must not spend requests.
- **Retries.** Timeouts, connection errors, HTTP 408, 429 and 5xx, an error object inside a 200, and an empty completion are retried with exponential backoff (2 s doubling to 60 s, plus jitter), honoring `Retry-After`, up to 6 times.
- **What fails at once instead:**
  - A 429 because a free model's shared upstream pool is busy gives up after 2 retries.
  - A 429 for the daily free-model allowance raises `DailyLimitError` at once.
  - Any other 4xx raises `LLMError` at once, quoting the upstream provider's own message.
- **Truncation.** A completion cut off at the token limit (`finish_reason: "length"`) raises `TruncatedError`, carrying the partial text; the client doesn't retry it, since the same request would be cut off again. It is cached as truncated (D-046, Nov 3): a cache hit raises `TruncatedError` again, with the same partial text and `cached` set, so a rerun takes the same retry path the first run took (extraction's one retry with a new seed), offline too. Before Nov 3 it wasn't cached, so a replay re-sent it. A `content_filter` stop raises `LLMError`.
- **Rate.** At most 20 requests a minute per process, the free-tier limit.
- **Money (D-023).** A model ID without `:free` spends the team's shared credit. On a cache miss, a paid request is sent only if all of these hold:
  - the caller passes `allow_paid=True`;
  - the model has a price ceiling in `models.ROUTING`. Only the note generator has one. Adding an entry approves spending on that model, so it needs a decision record first.
  - the call sets `max_tokens`, which bounds what an answer can cost;
  - the attempt's worst case fits under `POLICYLENS_MAX_SPEND_USD` (default $0.50) for the whole process.
- **The cap, in detail.**
  - The cap covers every client in the process, through one thread-safe budget.
  - Before each attempt, retries included, the client reserves that attempt's worst case: the request's UTF-8 bytes plus 64 tokens per message as the prompt, plus `max_tokens`, at the ceiling price. Byte-level tokenizers never make more tokens than bytes.
  - After the attempt, the reservation settles to the real cost. An attempt that would pass the cap is never sent: `SpendLimitError`.
  - An attempt that may have been billed without an answer is charged its full worst case: a read timeout, a 408 or 5xx, or a 200 carrying an error.
  - An attempt refused unbilled costs nothing: a 429, another 4xx, or a connection that never opened.
- **Routing.** Each paid request carries OpenRouter's `provider` preferences from `models.ROUTING`:
  - cheapest provider first;
  - never above the ceiling (dollars per million tokens);
  - bf16, fp16 or fp8 weights only, never fp4.
- **Cost accounting.** Each response is charged at the cost OpenRouter reports. If the cost is missing, its tokens are charged at the ceiling. With no usage at all, the cost is unknown and the process makes no more paid calls. Truncated and empty answers are charged too, because providers bill them.
- **Spend log.** Every attempt that left the machine, free or paid, is appended to `.cache/llm/spend.jsonl`, including errors and timeouts.
  - Each line has the model, provider, prompt version, outcome, tokens and cost.
  - An estimated cost is flagged, and an unknown cost is `null`.
  - Messages and the key are never written there. Cached replays aren't logged.
- **Account.** `uv run python scripts/llm_spend.py` prints the team account's usage and remaining credit (one free request), plus this machine's log by model and day. Run it before and after every paid batch.
- Replaying a cached paid response costs nothing, so it needs no flag and isn't capped.
- **Key.** Read from `OPENROUTER_API_KEY` (loaded from `.env`) only when a request is sent; never logged, never in an error message or `repr`.
- **Privacy.** Free endpoints may log prompts: send only synthetic or public text, never commercial guideline text (D-014).

`scripts/llm_smoke.py` checks every free role and the account's limits with five requests, and writes `evals/results/env/<date>-llm-smoke.json`. What it found on Oct 28 is in D-017.
