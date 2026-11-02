# D-039: The pipeline's reranker orders fusion's passages instead of choosing them

- **Status:** Accepted (Nov 2). Track C built it on Nov 1 and asked the team the same day to pick (a), (b) or (c) below, recommending (b), this record. Track B agreed on Nov 1. Track A agreed on Nov 2, as the contract's originator: "bge-reranker-v2-m3 reranks" still holds, since it orders fusion's passages.
- **Date:** 2026-11-01
- **Decided by:** Track C

## Context
- **The C8.4 ablation** (`evals/results/2026-11-01-retrieval-ablation-v1-silver-train-validation` and `…-k7`) ran on 160 train and validation cases, 1,909 silver spans. The reranker's choice costs recall:
  - at k=5, `hybrid` 0.86 and `hybrid_rerank` 0.72;
  - at k=7, 0.91 and 0.80.
- **Where the loss sits:** on the red flags and C15. Only C2 gains, 0.89 against 0.82 at k=7.
- **The contract names it.** The signed Development Contract's specification says "bge-reranker-v2-m3 reranks", and PLAN.md §5 puts it after fusion. Taking it out of the pipeline needs a PLAN.md fix and a signed amendment.

## Decision
The pipeline retrieves with `hybrid_reordered`:
- fusion (BM25 and BGE-M3, RRF) chooses each criterion's top 5;
- bge-reranker-v2-m3 puts them in its order.

The model sees `hybrid`'s passages, so recall@5 is `hybrid`'s 0.86, and the reranker still reranks. `hybrid_rerank` stays in the ablation as the measured arm.

## Alternatives considered
- **(a) Keep `hybrid_rerank`:** recall@5 0.72. It loses most on the red flags, where a missed screen sends the case to a person.
- **(c) Amend the contract and PLAN.md §5,** so the pipeline runs on `hybrid` alone. The recall is the same as this, and the description would match what the reranker does, but it needs a signed amendment. If the team picks it, this record is superseded.
- **Fusion's top 5 plus the reranker's top 5** (about 7 passages per criterion): 0.89. That is below `hybrid` at 7 (0.91), so its gain came from the extra passages.
- **The claim alone as the reranker's query:** 0.79 at k=5 (a diagnostic run).

## Consequences
- **The reranker no longer changes recall.** It only orders the passages, which sets their numbering and the "check first" list in the prompt. Whether that order helps extraction isn't measured.
- **The final report says so:** the reranker orders only, and why.
- **k stays 5.** k=7 lifts recall to 0.91 but lengthens the prompt, so it gets its own test.
- **Cut against order in one table,** as Track A asked: `evals/results/2026-11-02-retrieval-ablation-v1-silver-train-validation-ordered` and `…-ordered-k7` run all five modes, and the table is in `docs/status/C7.3-baseline-gate.md`.
- **The earlier runs used `hybrid_rerank`:** the pipeline runs before this one, `…-validation-silver` and `…-validation-silver-retry`.
- **On the pipeline** (`evals/results/2026-11-02-pipeline-v1-validation-silver-reordered`, 40 silver validation cases), silver spans recalled went from 0.40 to 0.49. Outcomes didn't improve, because stage 2 still accepts too few spans (`docs/status/C7.3-baseline-gate.md`).
