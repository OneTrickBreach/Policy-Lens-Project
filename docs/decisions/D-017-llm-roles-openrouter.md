# D-017: LLM roles run on OpenRouter's free tier for now

- **Status:** Accepted
- **Date:** 2026-10-12
- **Decided by:** the team

## Context
We need three LLM roles from three different model families (D-010): note generation, span extraction, and a stage-2 judge for comparison. Our budget is effectively zero, and OpenRouter offers free variants of capable open-weight models.

## Decision
| Role | Model | Family |
|---|---|---|
| Note generator | Google Gemma 4 31B | Google |
| Span extraction | NVIDIA Nemotron 3 Super (3.5 Lightning for fast dev loops) | NVIDIA |
| Stage-2 LLM judge (comparison only) | Thinking Machines Inkling Small | Thinking Machines |

- Embeddings, reranking and the main stage-2 verifier stay local (BGE-M3, bge-reranker-v2-m3, DeBERTa-v3).
- Exact OpenRouter model IDs are pinned in `policylens/llm/models.py` at first use (task C5.6) and recorded here.
- If rate caps or quality hold us back, we add credits and move that role to a stronger paid model, recorded as a new decision.

## Alternatives considered
- **Paid frontier APIs from the start:** better quality, but no budget is approved.
- **A local LLM on the Track C GPU:** possible at 4-bit, but a slower and weaker fit for generation at our volume.
- **Rejected free models:**
  - Poolside Laguna and Dots3-Note Preview are being retired before the project ends.
  - LiquidAI LFM2.5 keeps prompts for training.
  - Inception Mercury Decide reports its own certainty as the decision signal, which violates D-005.

## Consequences
- **Rate caps:** free models allow 20 requests/min and 50/day; a one-time $10 purchase raises that to 1,000/day. Extraction therefore handles all of a case's criteria in one call, and the LLM judge sees only a sample.
- **Reproducibility:** free models can disappear, so every response is cached under a key covering model, prompt version, criteria and document hashes.
- **Privacy:** free endpoints may log prompts, so only synthetic or public text is ever sent.

## Pinned model IDs
Pinned in `policylens/llm/models.py` by C5.6 and checked against OpenRouter's live model list on 2026-10-28. The smoke run is in `evals/results/env/2026-10-28-llm-smoke.json`.

| Role | Pinned ID | Free endpoint on Oct 28 | Paid endpoint |
|---|---|---|---|
| Note generator | `google/gemma-4-31b-it:free` | Rate-limited upstream: one provider, a pool shared by every OpenRouter user (HTTP 429 on all 7 tries of the smoke run, and on one diagnostic request after it) | `google/gemma-4-31b-it`, 16 providers, about $0.10/M in, $0.34/M out |
| Span extraction | `nvidia/nemotron-3-super-120b-a12b` (paid) | **None exists** | $0.30/M in, $2.40/M out, about $4 per full dev run |
| Extraction, fast dev loops | `nvidia/nemotron-3.5-lightning:free` | Works (3 s) | — |
| Extraction, free candidate | `nvidia/nemotron-3.5-super-vl:free` | Works (0.4 s) | — |
| Stage-2 LLM judge | `thinkingmachines/inkling-small:free` | **Refused** (HTTP 403: free Inkling is "only available on agentic harnesses") | `thinkingmachines/inkling-small`, $0.45/M in, $1.20/M out |

The account has the $10 unlock and a $10 credit limit on the key. `/api/v1/key` reports `is_free_tier: false`, and its `rate_limit` field is deprecated. So the limits of 1,000 free requests a day and 20 a minute are OpenRouter's documented ones for an unlocked account; neither was measured. The client refuses a paid ID on a cache miss unless the caller passes `allow_paid=True`.

**Settled since:**
- The note generator uses the paid Gemma endpoint (D-023): about $1 per full generation pass, not per project. Regenerations add to that, about $2–4 over the project.
- The judge uses the paid Inkling endpoint, for card F2's comparison runs only (D-041). Measured on Nov 2, F2's 2,000 calls come to about $1–2, with a bound of about $7.

**Open (a team decision, not made here):**
- whether extraction pays for Nemotron 3 Super, or the contract's specification (Appendix A, F2 names "Nemotron 3 Super") is amended to the free Nemotron 3.5 Super. That change needs a signed amendment (Contract Clause 6) and a new decision record.
