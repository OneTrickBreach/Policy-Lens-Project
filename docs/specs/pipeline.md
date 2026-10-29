# PolicyLens v0 pipeline (Phase 3: the Nov 3 Pipeline skeleton)

`policylens/pipeline.py` runs the whole §5 chain on one case:

```
hybrid retrieval (BM25 + BGE-M3, RRF, bge-reranker; top 5 per criterion)
  → 3 extraction samples (Nemotron 3.5 Lightning, free; EvidenceCandidates only)
  → stage 1 (verbatim at offsets, this case only)
  → stage 2 (DeBERTa-v3-large NLI against the stance's implied claim)
  → the §5 tree walk (decide/aggregate.py) → Decision
```

```bash
uv run python scripts/run_eval.py pipeline --tree ... --cases ... --red-flags ... --gold ... --name v0-dev
```

It needs the Track C GPU and the pinned local models. The runner records a per-case trace: sample failures, problems, candidates per sample, stage-1 rejections, each sample's statuses, retrieval agreement, and cache hits.

## How the samples combine (C8.2)

- **Samples.** Sample 0 is exactly B1's request, so it is served from B1's cache. Samples 1 and 2 run at temperature 0.7 with their own seeds.
- **Evidence is the union.** A span any sample found counts once, after stage 1 and stage 2. A refutation only one sample finds still blocks approval. On the fixtures, that is what stops the contradiction case B1 approves.
- **Self-consistency** is the share of criteria whose per-sample statuses agree. It needs at least two working samples; otherwise it is 0.
- **Rule 3 (D-021).** If the samples disagree about a red-flag leaf, that leaf is `NEEDS_JUDGMENT`, so the case escalates, never a records request.
- **Failures.** A failed sample is left out. If every sample fails, every criterion is `NEEDS_JUDGMENT`.
- **Unusable items.** Dropped or unattributable items follow B1's rule: the affected criterion, or every criterion, becomes `NEEDS_JUDGMENT`.

## A v0 choice that C10.1 must confirm

Suppose a span passes stage 1 but stage 2 doesn't accept it (a near-miss, or a contradicted span), and nothing qualifies. §5 calls that `NOT_DOCUMENTED`. §7.3 says `NOT_DOCUMENTED` has no verified evidence, and the schema enforces it, so the `Decision` would fail validation.

**v0 reads it as `NEEDS_JUDGMENT`** (`decide.leaf_status`). The chart does say something, so a nurse looks, rather than the provider being asked for records (D-002). On the near-miss fixture this gives the gold outcome, `ESCALATE`. Settling it is C10.1's job, with an ADR.

## Confidence (v0)

The structural components (D-005) are:
- the share of automatable leaves;
- the mean BM25-versus-dense agreement;
- self-consistency;
- whether all cited spans passed stage 1;
- the lowest stage-2 score among the spans supporting `MET` criteria.

v0 sets `confidence` to the weakest of them and applies **no threshold**: rule 5 and the operating point come from the risk–coverage curve on dev (C10.2).

## Not yet

- **The Inkling judge** (C8.3's second verifier): it waits for a paid-model decision.
- **The final extraction model** (D-017): until then, B1 and the pipeline both run Lightning, so a comparison between them is architecture only.
- **Red-flag leaves** come from `--red-flags` until the tree schema can mark them.
