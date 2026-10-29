# Local models (C5.5)

The four models of PLAN.md §10.1 are pinned in `policylens/local_models.py`: exact commit SHAs, and only the files each one needs (no ONNX, no images).
- **Download.** `scripts/fetch_models.py` downloads them into `.cache/hf/hub`: 5.85 GB, or 5.45 GiB.
- **Loading.** Everything else loads them with `local_models.path(role)`. It passes `local_files_only=True` and that cache directory explicitly, so it never touches the network and never looks outside the project. A test with sockets blocked holds it to that.

| Role | Model | License | bf16 weights | One model alone, a batch | One call |
|---|---|---|---|---|---|
| `embedder` | BAAI/bge-m3 | MIT | 1,083 MiB | 1,273 sequences/s (16 sequences) | 8.8 ms |
| `reranker` | BAAI/bge-reranker-v2-m3 | Apache-2.0 | 1,083 MiB | 690 pairs/s (8 pairs) | 8.9 ms |
| `nli_large` | DeBERTa-v3-large-mnli-fever-anli-ling-wanli | MIT | 830 MiB | 350 pairs/s (8 pairs) | 21.6 ms |
| `nli_base` | DeBERTa-v3-base-mnli-fever-anli | MIT | 359 MiB | 624 pairs/s (8 pairs) | 11.4 ms |

- **Where and with what.** Measured Oct 28 by `scripts/local_models_smoke.py` on the RTX 5070 Ti Laptop GPU (12,199 MiB, sm_120). The software was torch 2.11 with CUDA 12.8, transformers 5.21 and sentence-transformers 6.2. The `track-c` extra pins those versions as floors: older ones lack the `dtype=` argument and would load fp32 without saying so.
- **Raw results** are in `evals/results/env/2026-10-28-local-models-smoke.json`. Every number below comes from that file.
- **Precision.** Each model's dtype is read back from the loaded weights, not assumed.

## What the 8 hand pairs showed

The 8 pairs are synthetic and written for the test, so treat this as a sanity check, not a result.

- **All four fit at once.**
  - Loaded together they take 3,368 MiB. Running one 8-pair batch through each peaks at 3,403 MiB, of 12,199.
  - Fine-tuning memory was not measured; that's C9's job.
- **bf16 is safe for stage 2.**
  - The NLI probabilities differ from fp32 by at most 0.0077 (large) and 0.0027 (base).
  - Both checkpoints are stored in fp16, so the fp32 reference is the stored weights upcast. This checks bf16 *compute*.
- **Off-the-shelf NLI catches negation and the near-miss, but misses clinical inference.**
  - NLI-large agreed with the expected label on 6 of 8 pairs. It got both negations, the near-miss ("started PT last week"), the vague duration and the unrelated span right.
  - It called two true supports neutral. Both need clinical knowledge to read:
    - "progressive weakness of ankle dorsiflexion" → "progressive neurological deficit";
    - "pain radiates below the knee; straight leg raise positive" → "signs of radiculopathy".
  - That is the case for the fine-tuned verifier (C9), and a likely first entry in `docs/failure-taxonomy.md`.
  - NLI-base read the near-miss as `CONTRADICTED` rather than `NOT_ENTAILED`. That still rejects it, so it scores 5 of 8 on labels and 6 of 8 on accept-versus-reject.
- **Dense similarity doesn't see negation or duration.**
  - BGE-M3 gave "denies saddle anesthesia" a cosine of 0.717 with "has saddle anesthesia", higher than the true support (0.666).
  - The near-miss also scored above the real six weeks (0.682 vs 0.666).
  - Retrieval finds the topic, and stage 2 has to judge it, as designed.
- **Use the reranker to order, never to threshold.**
  - **It works.** It reproduces its model card (logits 5.25 for the panda passage, −8.19 for "hi").
  - **Its absolute scores mean nothing to us.** With a declarative claim as the query, every logit was negative, true supports included: −6.25 (four weeks of care), −3.30 (deficit), −2.50 (radiculopathy).
  - **Its order is right.** For one criterion and three spans, it ranked the true support first, the near-miss second and the unrelated span last, whichever way the query was phrased:

    | Query | Support | Near-miss | Unrelated |
    |---|---|---|---|
    | the claim | −6.25 | −8.69 | −10.94 |
    | a question | −4.56 | −5.34 | −10.25 |
    | keywords | −1.16 | −2.58 | −11.06 |

  - **For C8.1:** keyword-style queries separate best, and the reranker's rank, not its score, should feed fusion.
