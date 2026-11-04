# Logged runs

Each folder is one run, `<date>-<name>/`. Its `config.json` holds:
- the commit, and whether the tree was clean;
- every input file's SHA-256;
- the models, the prompt versions, the seed and the environment.

`metrics.json` holds the numbers, with a Wilson 95% interval on every proportion. No run is ever overwritten or deleted. When a newer run replaces one, this index marks it superseded. Validation numbers are tuning numbers ([`docs/leakage.md`](../../docs/leakage.md)).

## Current

| Run | What it is |
|---|---|
| `2026-11-04-b0-validation-silver`<br>`2026-11-04-b1-validation-silver`<br>`2026-11-04-pipeline-validation-silver` | **The baselines and the pipeline on validation's silver pool** (40 cases), on the same cases, labels, tree and metrics, from the committed files. These are the runs `scripts/reproduce.py` rebuilds and must match. Logged at `536a2b6`, on a clean tree |
| `2026-11-03-stage2-validation-gold-round1`, `2026-11-03-stage2-validation-silver` | C9.3: stage 2 against gold and silver support labels (D-047). Gold is round 1, provisional until the settle |
| `2026-11-02-retrieval-ablation-v1-silver-train-validation-ordered`, `…-ordered-k7` | C8.4: the retrieval ablation after D-039 (the reranker orders fusion's passages) |
| `env/` | The Track C machine's checks: the local models on the GPU (C5.5), the LLM endpoints, the pipeline on fixtures, the judge |

**Silver labels.** The current runs score on `data/gold/silver_dev.jsonl` as main holds it. Track B's Nov 3 silver update (PR #12) changes 62 statuses. Once it merges, the three runs are logged again on it (`reproduce.py --log`), and this table points at those.

## Superseded

Kept as the record of how the numbers moved. They read case and label subsets from the git-ignored `.cache/`, so a fresh clone can't rebuild them. The current runs above replace them.

| Runs | Why they were superseded |
|---|---|
| `2026-11-03-b0-v2-validation-silver`, `…-d044`, `…-part2` | B0 v2 on the silver labels before, during and after the Nov 3 silver update (the `-part2` labels are PR #12's) |
| `2026-11-03-b1-v1-validation-silver-extract-v3`, `…-part2` | B1 with extraction prompt v3, before and after the silver update |
| `2026-11-03-pipeline-v1-validation-silver-advisory` | pipeline-v3, stage 2 advisory (D-047), on the updated silver labels |
| `2026-11-03-pipeline-v1-validation-silver-extract-v3`, `…-onset`, `…-onset-cited`, `…-onset-cited-part2` | the onset-date check's steps (D-043) |
| `2026-11-02-b0-v1-validation-silver`, `2026-11-02-pipeline-v1-validation-silver-reordered` | B0 v1; the pipeline after D-039 |
| `2026-11-01-b1-v1-validation-silver`, `…-retry`<br>`2026-11-01-pipeline-v1-validation-silver`, `…-retry` | the first validation runs |
| `2026-11-01-retrieval-ablation-v1-silver-train-validation`, `…-k7` | the ablation before D-039 |
| `2026-11-01-b0-v0-train5-a8.2`, `2026-11-01-pipeline-v0-train5-a8.2`, `2026-11-01-pipeline-v1-train5-a8.2`, `2026-11-01-pipeline-v1-train5-extract-v2` | five train cases, for Track A's review wireframe (A8.2) and the prompt's first fixes |
