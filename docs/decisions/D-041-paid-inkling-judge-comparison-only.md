# D-041: The stage-2 judge uses the paid Inkling Small endpoint, for card F2's comparison only

- **Status:** Accepted (Nov 2), on the conditions both tracks set in the group that day.
  - Track B agreed on the condition that the judge is sampled, behind the spend guard, with a record.
  - Track A gave four conditions (under Decision). On Nov 2 it checked this record against them and found all four met.
- **Date:** 2026-11-02
- **Decided by:** Track C, with Track A and Track B

## Context
- **The contract names the judge.** Its specification says DeBERTa-v3 "and the Thinking Machines Inkling Small judge verify" the quotes. Card F2 makes it the foundation-model candidate among its four stage-2 verifiers.
- **The free endpoint is closed to us.** On Oct 28 it refused API pipelines (HTTP 403: "only available on agentic harnesses", D-017). The paid one has one provider, DeepInfra, at fp8 for $0.45/M input and $1.20/M output.
- **D-017 left paying open,** at "under $1, since the judge sees only a sample". Card F2 budgets up to 2,000 calls: 960 for the trials, 240 for the final validation run and 720 for dev-test.

## Decision
`policylens/verify/judge.py` calls the paid `thinkingmachines/inkling-small` endpoint. That's the same model as the free one, so the contract is unchanged. Track A's four conditions:
1. **The cost, corrected.** It's measured on the Nov 2 smoke run, 9 calls on 3 silver validation cases:
   - each call used 700–800 tokens in and 130–340 out, and cost $0.0003–0.0005;
   - so F2's 2,000 calls come to about $1. Wider context and few-shot examples make prompts longer, so plan for $1–2;
   - the bound is about $7: every call with a few-shot-length prompt, and its answer at the full 2,000-token cap.
2. **A cap per run.** Every call passes `allow_paid=True` and `max_tokens`, and routing caps the price at the list price (`models.ROUTING`). A process stops at `POLICYLENS_MAX_SPEND_USD`, default $0.50, enough for about 1,000 calls at the measured cost. Each F2 run sets its own cap after telling the group, as D-023 does for bulk generation.
3. **Only claim and quote pairs.** Each item is a criterion's claim, plus the quote with its sentence (`support.premise_for`, the pair DeBERTa reads). The model also gets our own few lines of instructions. It never sees the stance (D-009), the rubric, the ACR criteria, the policy wording or any commercial guideline (D-014, D-020). A test checks that the prompt holds exactly the pairs and nothing else.
4. **How "comparison only" fits F2.** The judge runs only in card F2's comparison runs (C11.1). The pipeline never calls it, and no outcome depends on it.
   - If F2's rule (c) selects it, a new record is needed before the pipeline calls it on every request. That record would cover the cost per case (three samples, about $0.0015) and sending each chart to an outside API.

The judge reads all of a case's pairs in one call, for three samples. A pair's `support_score` is the share of samples whose label maps, through stage 2's stance table, to `ENTAILED` (D-005). Its verdict is the one most samples return, and a 1–1–1 split is `NOT_ENTAILED` (`docs/specs/verify-support.md`).

## Alternatives considered
- **The free endpoint:** it refuses API calls.
- **Drop the foundation row from F2:** the contract's specification names the judge, so dropping it needs a signed amendment (Contract Clause 6).
- **A local open-weight judge on the Track C GPU:** that is also a different model from the one the contract names, so it needs an amendment too.

## Consequences
- **Code:**
  - `models.JUDGE` is now the paid ID, with a price ceiling in `ROUTING`. The free ID is kept as `JUDGE_FREE`.
  - `verify/judge.py` returns the same `Evidence` as `verify_support`, so F2 scores every candidate the same way.
- **The smoke run** is in `evals/results/env/2026-11-02-judge-smoke.json`: 9 calls, no failures or retries, $0.0036.
  - The judge's verdict matched DeBERTa's on 22 of the 34 spans, and it accepted 19 to DeBERTa's 11.
  - It's a plumbing check, not a result: it has no gold labels.
- **One provider.** If DeepInfra drops the model or raises its price, calls fail rather than reroute. Every response records the provider that answered.
- **Reasoning is nearly unused.** With a 1,000-token thinking budget, the model thought for 0–177 tokens. Whether more thinking helps is one of card F2's prompt trials.
- **Card F2's write-up states two differences,** as Track A asked:
  - the judge reads all of a case's pairs in one call, while DeBERTa reads each pair on its own;
  - the judge ran at fp8, on one provider.
- **D-017** lists this as settled, and PLAN.md §10.2 records it beside the paid generator. PLAN.md §8 keeps D-017's original "free tier for now" summary, since that section is frozen. This is the move to a paid endpoint that D-017 allowed for.
