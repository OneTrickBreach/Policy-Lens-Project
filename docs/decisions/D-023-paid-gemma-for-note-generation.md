# D-023: Note generation uses the paid Gemma 4 31B endpoint, with spending guards

- **Status:** Proposed. The code enforces it since Oct 28, but D-017 makes paying a team decision, so it is Accepted once Track A and Track B confirm in the group.
- **Date:** 2026-10-28
- **Decided by:** Track C (owner of the LLM client); awaiting Track A and Track B

## Context
- **Free Gemma failed.** The free Gemma 4 31B runs on one Google AI Studio account, shared by every OpenRouter user. On Oct 28 it answered HTTP 429 to every request (D-017), so the note generator (B6.3) couldn't rely on it.
- **The contract names the model.** Its specification names Google Gemma 4 31B for the notes.
- **The paid endpoint is cheap.** The same model has 16 paid providers, the cheapest at $0.10/M input and $0.34/M output. That's about $1 per full pass of ~520 cases.
- **The free alternatives fall short.** Dots3-Note Preview and Xing4.0 are each served by one provider, have unknown quality on clinical notes, and would need a contract amendment.

## Decision
- Note generation uses the paid `google/gemma-4-31b-it`: the same model, so the contract is unchanged.
- Every paid call is guarded in `policylens/llm/`:
  - each call site passes `allow_paid=True`;
  - routing caps the price at $0.20/M input and $0.40/M output, and accepts bf16, fp16 or fp8 weights only, never fp4;
  - a process never commits more than `POLICYLENS_MAX_SPEND_USD` (default $0.50). Each attempt reserves its worst case, at the ceiling price with `max_tokens` (which paid calls must set), before it is sent;
  - every request is logged with its cost.

## Alternatives considered
- **Keep the free endpoint and retry at quiet hours:** costs nothing, but ~520 cases plus regenerations would depend on a pool we don't control.
- **Dots3-Note Preview or Xing4.0 (free):** unknown note quality, one provider each, and a signed amendment (Contract Clause 6).
- **Cheapest provider at any precision:** about 20% cheaper, but fp4 weights risk note quality, and reruns could land on different builds.

## Consequences
**Cost.** About $1–1.50 per full generation pass. Over the project, with prompt tuning, regenerated rejects and a possible silver-audit rerun (§9.5), about $2–4 of the shared $10.

**Running it.**
- A bulk run must raise `POLICYLENS_MAX_SPEND_USD` on purpose and tell the group first.
- Run `scripts/llm_spend.py` before and after each batch.
- Generate 5 cases first and check the real cost per case.

**Not decided here.** Paying for the judge (Inkling Small) or for extraction (Nemotron 3 Super) is still open. Neither has a price ceiling in `models.ROUTING`, so the client refuses both even with `allow_paid=True`. (Since Nov 2, the judge has one: D-041.)

**Supersedes.** Nothing in D-017. This is the "move that role to a paid model, recorded as a new decision" step D-017 anticipated.
