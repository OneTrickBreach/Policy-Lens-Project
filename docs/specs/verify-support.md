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
- **Deferred: the Inkling Small judge.** Its free endpoint refuses API pipelines (D-017), and paying for it hasn't been decided. Once it is, `verify/judge.py` adds it as a second scorer for the comparison study (C11.1), sampled.

**Known weaknesses, from the C5.5 smoke pairs:**
- **Clinical inference.** The off-the-shelf model calls "progressive ankle weakness" → "progressive neurological deficit", and a positive straight-leg raise → "radiculopathy", neutral. That is the case for fine-tuning (C10.3).
- **Negated near-misses.** The model reads "started PT last week" against "completed at least four weeks" as neutral, not a contradiction. So a REFUTES citation of a near-miss comes out `NOT_ENTAILED`. The decision logic doesn't read that as silence: a verified span that stage 2 didn't accept makes the criterion `NEEDS_JUDGMENT`, and on a `MET` criterion it blocks approval (`docs/specs/pipeline.md`). So the case goes to a nurse; it isn't `NOT_MET`, and it isn't a records request. How often this happens on dev is a number to watch.
