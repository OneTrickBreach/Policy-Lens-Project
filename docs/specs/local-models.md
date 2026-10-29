# Local models (C5.5)

The four models of PLAN.md §10.1 are pinned in `policylens/local_models.py`: exact commit SHAs, and only the files each one needs (no ONNX, no images). `scripts/fetch_models.py` downloads them into `.cache/hf` (5.5 GB). Everything else loads them with `local_models.path(role)`, which never touches the network.

| Role | Model | License | bf16 weights on GPU | Batch of 8 | One pair |
|---|---|---|---|---|---|
| `embedder` | BAAI/bge-m3 | MIT | 1.08 GB | 632 pairs/s | 10.7 ms |
| `reranker` | BAAI/bge-reranker-v2-m3 | Apache-2.0 | 1.08 GB | 691 pairs/s | 9.0 ms |
| `nli_large` | DeBERTa-v3-large-mnli-fever-anli-ling-wanli | MIT | 0.83 GB | 355 pairs/s | 21.3 ms |
| `nli_base` | DeBERTa-v3-base-mnli-fever-anli | MIT | 0.36 GB | 623 pairs/s | 11.1 ms |

Measured Oct 28 by `scripts/local_models_smoke.py` on the RTX 5070 Ti Laptop GPU (12 GB, sm_120, torch 2.11 with CUDA 12.8). Raw results are in `evals/results/env/2026-10-28-local-models-smoke.json`.

## What the 8 hand pairs showed

The 8 pairs are synthetic and written for the test, so treat this as a sanity check, not a result.

- **All four fit at once.** About 3.4 GB of weights, so the full pipeline runs on one GPU with room for fine-tuning batches.
- **bf16 is safe for stage 2.** The NLI probabilities differ from fp32 by at most 0.008 (large) and 0.003 (base).
- **Off-the-shelf NLI catches negation and the near-miss, but misses clinical inference.** NLI-large agreed with the expected label on 6 of 8 pairs. It got both negations, the near-miss ("started PT last week"), the vague duration and the unrelated span right. It called two true supports neutral:
  - "progressive weakness of ankle dorsiflexion" → "progressive neurological deficit";
  - "pain radiates below the knee; straight leg raise positive" → "signs of radiculopathy".
  
  Both need clinical knowledge to read. That is the case for the fine-tuned verifier (C9) and a likely first entry in `docs/failure-taxonomy.md`. NLI-base read the near-miss as `CONTRADICTED` rather than `NOT_ENTAILED`, which still rejects it, so it scores 6 of 8 on accept-versus-reject.
- **Dense similarity doesn't see negation or duration.** BGE-M3 gave "denies saddle anesthesia" a cosine of 0.72 with "has saddle anesthesia", higher than a true support. The near-miss scored above the real six weeks (0.68 vs 0.67). Retrieval finds the topic, and stage 2 has to judge it, as designed.
- **Use the reranker to order, never to threshold.** It reproduces its model card exactly (logit 5.27 for the panda example). But with a declarative claim as the query, every sigmoid score is below 0.01, even for a true support. The order is still right: support > near-miss > unrelated. Keyword-style queries separate better (0.25 vs 0.07 vs 0.00). C8.1 should test query phrasing and use the reranker's rank, not its score.
