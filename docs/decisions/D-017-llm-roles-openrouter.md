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
*To be filled in by C5.6.*
