# Card F2's comparison on dev-test (C11.1, Track C)

**Status (Nov 22):** built for the results presentation (Nov 24). Only the part of C11.1 the presentation needs is built: card F2's four rows on gold dev-test. The stage-2 ablation and the cost and latency instrumentation followed on Nov 25 (`docs/specs/stage2-ablation.md`), which completes C11.1.

## Running it

```bash
# 1. The frozen pipeline on dev-test: its stage-1-verified quotes are the pairs every row scores
uv run --no-sync python scripts/run_eval.py pipeline --tree data/criteria/criteria_tree.v1.json \
    --cases data/cases/dev/dev-test.jsonl --pool gold --pool silver --gold data/gold/dev.jsonl \
    --silver data/gold/silver_dev.jsonl --unblinded ishan \
    --red-flags-file data/criteria/red_flags.v1.json --name pipeline-dev-test --yes
# 2. Every F2 row on the same pairs (the judge's calls are paid)
POLICYLENS_MAX_SPEND_USD=3 uv run --no-sync python scripts/f2_compare.py \
    --pipeline-run evals/results/<date>-pipeline-dev-test --name f2-dev-test --yes
```

It needs the Track C machine, because the NLI rows run on the GPU. Commit the pipeline run before step 2, so the comparison's tree is clean.

## What it measures (card F2, fields 4 to 10)

- **The rows, as frozen.** Each row is rebuilt from its logged C9.3 run on settled gold validation, so it runs exactly as it was checked: the same scorer, weights hash, context width, template and mapping, and the judge's prompt version. A scorer whose name or weights differ is refused.

| Row | Runs | Spread |
|---|---|---|
| baseline | DeBERTa-v3-large, zero-shot, width 1 | deterministic, 1 run |
| classical | the frozen logistic regression, width 0 | one weights file, 1 run |
| deep | C10.3's three seeds, width 0 | 3 seeds |
| foundation | the Inkling judge `judge-v1-brief-k3`, width 1 | 3 runs of 3 samples |

  Each judge run draws its own samples (sample indexes 3r to 3r+2). Run 0 is the frozen row's draw, so the cache never returns one run's answers for another.
- **The pairs, all on the 40 gold dev-test cases:**
  - **Pipeline spans:** every stage-1-verified quote in the pipeline run. *Support precision* is `metrics.support_precision` with the row's verdicts in place of the run's: the share of ENTAILED verdicts a gold span confirms.
  - **Gold spans:** every span of the settled gold labels. *Disagreement* with the person's support label and *support recall* (the share of gold-ENTAILED spans judged ENTAILED) are on gating leaves, as C9.3 counts them.
  - **The slice:** every near-miss the generator planted, from `labels/gap.silver_for` on the generation records, paired with the stance it invites (SUPPORTS). The *catch rate* is the share not judged ENTAILED. A near-miss the settled gold confirms as real support is a label error: it is counted apart and kept out of the rate.
- **Calibration:** Platt scaling is fit on the row's own validation gold spans. *ECE* (10 equal-mass bins, or one bin per raw value for the judge's four values) and the *Brier score* are then computed on the dev-test gold spans. Spans the onset check reads by code are left out.
- **Spread:** the mean and sample SD across a row's seeds or runs, with the count.
- **The rule (field 10, `eval/f2.py`),** at each row's median seed by catch rate:
  1. **Eligible** needs all four: precision's Wilson lower bound ≥ 0.95, disagreement ≤ 0.10, recall ≥ 0.80 and ECE ≤ 0.10.
  2. **The earliest eligible row** in the order baseline, classical, deep, foundation is kept, unless a later one catches significantly more near-misses than every earlier eligible one. "Significantly" means McNemar's exact test at p < 0.05.
  3. **Foundation** must also beat the other three.
  4. **With none eligible,** stage 2 stays advisory, and the best catcher runs as a veto.

  The output says what the rule gives on these numbers. The decision record is the team's.

## Checked against the logged runs

`--partition validation`, run on the logged gold validation pipeline run, reproduces exactly:
- the C9.3 disagreement of every row: 0.368, 0.085, 0.079, 0.057 and 0.054;
- the pipeline's own support precision with the gating verifier: 222 of 249.

So the harness reads the pairs as the pipeline and C9.3 do. The measures have unit tests (`tests/eval/test_f2.py`), including the judge's draws against the frozen row's, with a fake client.

## Outputs

`evals/results/<date>-<name>/` holds three files:
- `config.json`: every input's SHA-256, the pipeline run, the rows' validation runs and the spend;
- `metrics.json`: per row and seed, the summary across seeds, McNemar's tests on the slice and the rule;
- `pairs.jsonl`: every row's verdict and score per pair, by ID and offsets, never text.

Dev-test only, never the holdout (D-008).
