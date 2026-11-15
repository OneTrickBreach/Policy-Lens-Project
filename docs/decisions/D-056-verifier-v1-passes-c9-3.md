# D-056: The fine-tuned verifier v1 (C10.3) passes C9.3 on settled gold validation; gating waits for Track A

- **Status:** Proposed (Nov 14) by Track C.
  - **The measurement** is Track C's (C10.3, C9.3's script).
  - **Returning stage 2 to gating** is the record D-047 requires (Track A's addition 2). It takes effect only once Track A accepts it, and it must merge before read 2's pre-registration. Until then, `STAGE2_MODE` stays `"advisory"` and the pipeline keeps the pinned DeBERTa-v3-large.
- **Date:** 2026-11-14
- **Decided by:** Track C (measurement); Track A (gating)

## Context
- **D-047:** stage 2 is advisory because the pinned NLI model disagreed with gold support labels on 43% of spans. "A verifier that passes C9.3 on settled gold validation (disagreement at most 10%) gates approval again, with its own record."
- **C10.3** fine-tunes DeBERTa-v3-base on silver pairs, using card F2's grid and 3 seeds, and is validated on gold dev.

## What was trained
- **Pairs** (`policylens/train/verifier_data.py`, `verifier-data-v1`):
  - **Train:** the fixed B9.2 silver on the train partition, 986 silver pairs plus 734 hard negatives for seed 20261030. Each pair is the premise stage 2 sends and the leaf's claim, labeled entailment, contradiction or neutral.
  - **Selection:** 405 silver validation pairs.
  - **Template-disjoint by partition (B8.2).** Spans the onset check reads by code are left out.
- **Grid** (`policylens/train/finetune.py`, start `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli@6f5cf0a2`):
  - learning rate {1, 2, 3}e-5 × class weighting {on, off} × {3, 5} epochs × seeds {20261030, 20261031, 20261032}, 36 runs in 27 GPU-minutes (card F2's budget: 8 GPU-hours);
  - early stopping on silver-validation macro-F1.
- **Selection, fixed before any gold number** (`finetune.select`):
  - the grid point with the best mean silver-validation macro-F1 was lr 3e-5, weighting on, 5 epochs (0.975, SD 0.009 across seeds);
  - its median seed is 20261030;
  - **the checkpoint is `policylens-verifier-v1/lr3e-05-won-e5-s20261030@6d3664b6333a`.**
  - Results: `evals/results/2026-11-15-c10.3-verifier-v1/`, at a7ade29, clean.

## The C9.3 measurement on settled gold validation
`scripts/validate_stage2.py` scores 644 gating spans, with Track C's labels as unblinded (D-033) as on Nov 3, at fb256e5, clean. Intervals are Wilson 95%.

| Verifier | Disagreement | False acceptance (person rejected) | False rejection (person accepted) | Accepted spans gold confirms |
|---|---|---|---|---|
| DeBERTa-v3-large NLI (pinned) | 282/644 = 0.438 [0.400, 0.476] | 23/164 = 0.140 | 259/480 = 0.540 | 221/244 = 0.906 |
| **v1, seed 20261030 (selected)** | **51/644 = 0.079 [0.061, 0.103]** | 16/164 = 0.098 [0.061, 0.153] | 35/480 = 0.073 | 445/461 = 0.965 [0.944, 0.979] |
| v1, seed 20261031 | 37/644 = 0.057 [0.042, 0.078] | 8/164 = 0.049 | 29/480 = 0.060 | 451/459 = 0.983 |
| v1, seed 20261032 | 35/644 = 0.054 [0.039, 0.075] | 8/164 = 0.049 | 27/480 = 0.056 | 453/461 = 0.983 |

- **Seed spread:** the standard deviation is 0.014 in disagreement and 0.028 in false acceptance.
- **All leaves, judgment leaves included:** the selected seed's disagreement is 0.116.
- **Silver validation:** disagreement is 0.412 for the pinned model and 0.010 for v1. Silver is in distribution for v1, so it says little.

## Decision
1. **v1's selected checkpoint passes C9.3 by its rule.** Its disagreement is 7.9%, at most 10%.
   - It doesn't clear the line with certainty: its interval reaches 10.3%.
   - On spans people rejected, it still accepts 9.8%.
   - The other two seeds clear the line, but choosing one of them now would be choosing on gold, so the pre-registered median stays.
2. **Proposed to Track A: gate mode with this checkpoint** (`STAGE2_MODE = "gate"`, stage 2 = v1, rule 5 at D-055's 0.3161). It doesn't take effect until Track A accepts. Three things come before gating:
   - **Track A's acceptance**, before read 2's pre-registration (D-047);
   - **the checkpoint archived outside `.cache/`.** The weights (370 MB) aren't in git, a fresh clone can't rebuild them byte for byte (GPU nondeterminism), and where to store them is a team decision. Retraining reproduces the recipe, not the bytes;
   - **re-recording the reproduce and fast-gate suites** with v1's verdicts, on the Track C machine.
3. **Card F2's comparison** (C11.1, on dev-test after the row freeze) can still choose another verifier. Its eligibility rule is stricter: support precision with a Wilson lower bound ≥ 0.95 on pipeline spans, recall ≥ 0.80, and ECE ≤ 0.10.

## Alternatives considered
- **Gate now on the point estimate:** D-047's addition 2 needs this record accepted, and the interval and the 9.8% false acceptance are Track A's call.
- **Deploy the best gold seed:** that would select on gold validation, and C9.3 would no longer be out of sample.
- **Keep the pinned model:** it disagrees with people on 44% of spans.

## Consequences
- **No pipeline change.** Stage 2 stays advisory, and the logged runs keep the pinned model. D-047 gets its settled-gold re-measure: 0.438, so it stays advisory.
- **If gating is accepted, almost nothing approves yet.** On validation, 1 of 80 cases would (D-055). The limit is extraction's readings of the documentation leaves (F-010), so the gain now is the verdicts nurses see: 96.5% of v1's acceptances are confirmed, against 90.6% for the pinned model.
- **Card F2's deep row** gets these three seeds. Calibration (Platt on validation, then ECE and Brier on dev-test) is F2's, under C11.1.
