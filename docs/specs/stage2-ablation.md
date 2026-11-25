# The stage-2 ablation and cost and latency (C11.1, Track C)

**Status (Nov 25):** done on validation (both pools) and dev-test (both pools). With card F2's comparison (`docs/specs/f2-comparison.md`), this completes C11.1: the three-way verifier comparison, the stage-2 ablation, and cost and latency instrumentation.

## Running it

```bash
uv run --no-sync python scripts/stage2_ablation.py --partition validation   # replayed, no GPU or key
uv run --no-sync python scripts/stage2_ablation.py --partition dev-test     # Track C machine, GPU
```

Run it from a clean, committed tree; each arm records `git_dirty`. Commit the validation runs before the dev-test ones.

## The arms (`policylens/eval/stage2_ablation.py`)

| Arm | What stage 2 does |
|---|---|
| `gate` | The frozen pipeline (F3/policylens, D-056): stage 2's verdict decides whether a quote counts |
| `advisory` | Stage 2 can force an escalation and never approves (D-047; card F2's fallback, field 11, the release candidate's mode) |
| `off` | No support check: every quote that passed stage 1 counts for its stance. The onset date check stays: it is a rule read by code (D-043), not stage 2's judgment |

- **Only stage 2 differs:**
  - All three use the gating verifier's rule-5 operating point.
  - Retrieval is memoized per case in one process, and the extraction answers come from the same recording or cache, so every arm reads the same quotes.
  - The gate arm is checked against the logged run.
- **Nothing frozen is edited.** For one arm's run, `arm()` wraps `pipeline._stage_1` and `pipeline.verify_support` at run time, then restores them; a test checks they're restored even when a run fails. `evals/row_freeze.json` still passes.
- **The instrumentation:** per case and arm, the seconds in retrieval, extraction (with call and cache counts), stage 1 and stage 2. The runner's trace keeps each case's total seconds and cost. A cached answer isn't a latency, so extraction's latency is estimated from the uncached logged run: each case's total, less this run's retrieval, stage 1 and stage 2.

## Results

The runs are `evals/results/2026-11-25-stage2-ablation-{validation-silver,validation-gold,dev-test}-{gate,advisory,off}`, with each partition's `…-stage2-ablation-<partition>/summary.json`.

| Partition, pool | Arm | Approvals (false) | Decision accuracy | Support precision |
|---|---|---|---|---|
| Validation, gold | gate | 0 (0) | 0.325 | 222/249 = 0.89 |
| | advisory | 0 (0) | 0.325 | 222/249 = 0.89 |
| | off | **1 (1)** | 0.325 | 235/437 = 0.54 |
| Validation, silver | gate | 1 (0) | 0.300 | 246/279 = 0.88 |
| | advisory | 0 (0) | 0.275 | 246/279 = 0.88 |
| | off | 1 (0) | 0.275 | 246/464 = 0.53 |
| Dev-test, gold | gate | 0 (0) | 0.475 | 256/305 = 0.84 |
| | advisory | 0 (0) | 0.475 | 256/305 = 0.84 |
| | off | **1 (1)** | 0.475 | 268/529 = 0.51 |
| Dev-test, silver | gate | 0 (0) | 0.375 | 273/324 = 0.84 |
| | advisory | 0 (0) | 0.375 | 273/324 = 0.84 |
| | off | 0 (0) | 0.375 | 274/527 = 0.52 |

- **Every gate arm reproduces its logged run exactly** (`summary.json`, `matches_logged_run`): validation's from the recordings, and dev-test's live on the GPU, with all 277 extraction calls from the cache ($0).
- **What stage 2 buys:**
  - Without it, a false approval gets through on gold, both in validation and in dev-test.
  - Support precision falls by about a third, from 0.84–0.89 to 0.51–0.54: about half the quotes that pass stage 1 don't do what they claim.
- **Gate vs advisory:** they differ only on silver validation's one correct approval. Gate approves it; advisory sends it to a nurse. So advisory mode costs that one automation on dev and nothing on safety. Read 2's pre-registration (C12.1) settles the mode.

## Cost and latency (dev-test, 80 cases, Track C machine)

| Stage | Median per case | p95 |
|---|---|---|
| Retrieval (BM25 + dense + rerank, GPU) | 0.91 s | 1.21 s |
| Extraction (3 samples, free Nemotron 3.5 Lightning), uncached | 63.3 s | 129.7 s |
| Stage 1 (verbatim check) | 0.2 ms | 0.3 ms |
| Stage 2 (verifier v1, GPU) | 29 ms | 69 ms |

- **Extraction is about 98% of a case's time.** Stage 1, stage 2 and the decision add well under a second.
- **Money:** extraction uses a free model ($0). In card F2's comparison, the judge row cost $0.22 for 360 calls (`docs/specs/f2-comparison.md`), and the pipeline never calls it.
- **Caveat:** the extraction figure comes from one live run on a free endpoint, so the provider's load shapes it.

## Tests (`tests/eval/test_stage2_ablation.py`, fixture cases)

- The gate arm is the plain pipeline.
- The advisory arm approves nothing and records its mode.
- The off arm counts every verified quote except those the onset rule read.
- Every arm is timed, and retrieval runs once per case.
- The run-time wrapping is undone, even when a run fails.
- The uncached-extraction estimate subtracts the measured stages.
