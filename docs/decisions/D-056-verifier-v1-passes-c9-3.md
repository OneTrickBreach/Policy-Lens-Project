# D-056: The fine-tuned verifier v1 (C10.3) passes C9.3 on settled gold validation; gating waits for Track A

- **Status:** Accepted (Nov 17). Proposed by Track C on Nov 14.
  - **The measurement** is Track C's (C10.3, C9.3's script).
  - **Returning stage 2 to gating** is the record D-047 requires (Track A's addition 2). **Track A accepted it on Nov 17, on three conditions** (Decision 4). It must merge before read 2's pre-registration.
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

4. **Track A's conditions (Nov 17),** each met before gating:
   1. **The checkpoint is archived with its SHA-256 before gating.** It is a GitHub Release asset on the team's private repository, the same access as the code (NDA). Its weights' SHA-256 is in `data/data_version.json`, and the pipeline refuses weights with another hash. It is not a public Hugging Face repository.
      - **Met Nov 17:** the Release `verifier-v1` (tag at 6d0b736) holds the checkpoint's five files and a `SHA256SUMS`.
      - GitHub's own SHA-256 digest of the uploaded `model.safetensors` equals the archived `6d3664b6333a…`.
      - `verify.nli.gating_nli` refuses any other weights. `gh release download verifier-v1 -D .cache/verifier/v1/lr3e-05-won-e5-s20261030` fetches them.
   2. **The replay suites are re-recorded** with v1's verdicts, on the Track C machine.
      - **Met Nov 17,** live models with the LLM answers from the cache. Each replay reproduced its live run before the recording was replaced.
      - **Reproduce suites:** the pipeline approves 1 of 40 silver cases (correctly) and 0 of 40 gold.
      - **Fast gate:** evidence recall 0.496, as main's; support precision 0.930, against main's 0.855. The gate passes.
   3. **Read 2's pre-registration states two known limits:** v1's 9.8% false acceptance on spans people rejected, and its disagreement interval reaching 10.3%. Track C carries this into read 2's pre-registration (C12.1).

## Alternatives considered
- **Gate now on the point estimate:** D-047's addition 2 needs this record accepted, and the interval and the 9.8% false acceptance are Track A's call.
- **Deploy the best gold seed:** that would select on gold validation, and C9.3 would no longer be out of sample.
- **Keep the pinned model:** it disagrees with people on 44% of spans.

## Consequences
- **Until Nov 17: no pipeline change.** Stage 2 stayed advisory, and the logged runs kept the pinned model. D-047 got its settled-gold re-measure: 0.438, so it stayed advisory.
- **From the gating change (Nov 17):** `STAGE2_MODE = "gate"`, and stage 2 is v1's checkpoint, loaded from `.cache/verifier/v1/` and checked against its hash. Rule 5 is at D-055's 0.3161. The suites are re-recorded and the logged runs re-logged once, together with D-054's two routing fixes (`evals/results/2026-11-17-*-d056`, clean).
  - **Silver:** the pipeline approves 1 case (correctly), its decision accuracy is 12/40 (was 11), and its support precision is 0.882 (was 0.663).
  - **Gold:** no case approves, and support precision is 0.892 (was 0.795).
  - **B0 and B1:** only their records requests' wording changes.
- **If gating is accepted, almost nothing approves yet.** On validation, 1 of 80 cases would (D-055). The limit is extraction's readings of the documentation leaves (F-010), so the gain now is the verdicts nurses see: 96.5% of v1's acceptances are confirmed, against 90.6% for the pinned model.
- **Card F2's deep row** gets these three seeds. Calibration (Platt on validation, then ECE and Brier on dev-test) is F2's, under C11.1.
