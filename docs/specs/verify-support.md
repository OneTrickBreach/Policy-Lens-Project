# Stage 2: support verification (C8.3)

`policylens/verify/support.py` asks of every span that passed stage 1: does it really do what its stance says? (D-004)

```python
from policylens.verify.nli import DebertaNLI
from policylens.verify.support import verify_support

evidence = verify_support(evidence, tree, case, DebertaNLI())  # same order, with verdicts
```

- **Model.** DeBERTa-v3-large NLI (MNLI, FEVER, ANLI, LingNLI, WANLI), off the shelf: the pinned `nli_large` role, in bf16 on the GPU.
- **Pairs.** The premise is the span with its own sentence or line, so a fragment like "x6 weeks" can be read. It is capped at 400 characters around the span (about 100 tokens), cut at whitespace, and the span itself is always kept whole. Without the cap, a note in lowercase shorthand with no sentence breaks became the whole premise, and truncation cut the span out of what the model read. The hypothesis is the criterion's claim. Stage 2 never sees the retriever's or extractor's reasoning (D-009).
- **Verdict.** It is judged against the claim the stance implies (§7.3), so `ENTAILED` always means "the span does what its stance claims":

| Stance | NLI's top label | Verdict | `support_score` |
|---|---|---|---|
| SUPPORTS | entailment | `ENTAILED` | P(entailment) |
| SUPPORTS | contradiction | `CONTRADICTED` | P(entailment) |
| REFUTES | contradiction | `ENTAILED` | P(contradiction) |
| REFUTES | entailment | `CONTRADICTED` | P(contradiction) |
| either | neutral | `NOT_ENTAILED` | as above |

- **v0 decision rule.** v0 takes the top label. The operating threshold on `support_score` is chosen on dev in C10.2, and validated against gold support labels before it gates approval (C9.3).
- **Spans that failed stage 1** stay `UNCHECKED`, with no score and no verifier.
- **`verifier`** records the model and revision, e.g. `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli@b3546ea6b034`.

## The Inkling Small judge (`judge.py`, D-041)

Card F2's foundation-model candidate. It's for comparison only: F2's runs (C11.1) call it, and the pipeline never does.

```python
from policylens.verify.judge import verify_support_judge

j = verify_support_judge(evidence, tree, case)  # j.evidence: as verify_support returns it
```

- **Model.** The paid `thinkingmachines/inkling-small`, on its one provider (DeepInfra, fp8). Every call passes `allow_paid=True` and at most 2,000 output tokens, with a 1,000-token thinking budget. Routing caps the price at the list price, and the run stops at `POLICYLENS_MAX_SPEND_USD` (D-023).
- **Pairs.** They are DeBERTa's pairs: `premise_for` and the claim. Two citations of one span for one criterion are sent once.
- **The call.** All of a case's pairs go in one call, as numbered items. For each item the model says `ENTAILS`, `CONTRADICTS` or `NEITHER`, and answers in JSON. The prompt holds only these items and the instructions (`judge-v0`, zero-shot). No stance, rubric, policy wording or guideline text goes in it.
- **Verdict per sample.** The label maps through the table above, read as NLI's entailment, contradiction or neutral, so every candidate shares one mapping.
- **Three samples,** drawn as extraction draws them:
  - sample 0 at the model's default temperature, with no seed;
  - samples 1 and 2 at temperature 0.7, with seeds 1 and 2.
- **Score and verdict.**
  - `support_score` is the share of samples whose verdict is `ENTAILED` (D-005). With three samples it takes four values: 0, 1/3, 2/3 and 1.
  - The verdict is the one more than half the samples return. Otherwise, including a 1–1–1 split, it's `NOT_ENTAILED`.
- **Failures:**
  - An unreadable or cut-off answer is sent once more, with seed 1000 plus the sample's index. Any other failed call isn't retried.
  - A pair a sample skips, labels twice with different labels, or labels with an unknown word counts as `NEITHER` in that sample, and the sample's `problems` say so.
  - If every sample fails, the evidence stays `UNCHECKED`, and `failed` says why.
  - A cache miss offline and the spending cap stop the run.
- **Smoke run** (`scripts/judge_smoke.py`, `evals/results/env/2026-11-02-judge-smoke.json`): 3 silver validation cases with 3 samples each, on the pipeline's verified spans.
  - It made 9 calls, with no failures or retries, for $0.0036 in all.
  - The judge's verdict matched DeBERTa's on 22 of 34 spans.
  - It's a plumbing check: there are no gold labels in it.
- **Open for C11.1:** card F2 gives every candidate the span's sentence plus one sentence on either side. `premise_for` gives the span's own sentences, capped at 400 characters. That is one change for all four candidates, so F2 sets it.

**Known weaknesses, from the C5.5 smoke pairs:**
- **Clinical inference.** The off-the-shelf model calls "progressive ankle weakness" → "progressive neurological deficit", and a positive straight-leg raise → "radiculopathy", neutral. That is the case for fine-tuning (C10.3).
- **Negated near-misses.** The model reads "started PT last week" against "completed at least four weeks" as neutral, not a contradiction. So a REFUTES citation of a near-miss comes out `NOT_ENTAILED`. The decision logic doesn't read that as silence: a verified span that stage 2 didn't accept makes the criterion `NEEDS_JUDGMENT`, and on a `MET` criterion it blocks approval (`docs/specs/pipeline.md`). So the case goes to a nurse; it isn't `NOT_MET`, and it isn't a records request. How often this happens on dev is a number to watch.
