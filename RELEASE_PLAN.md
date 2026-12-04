# Release plan (Week 11)

**Status (Nov 24):** for the results presentation. Its numbers come from card F2's comparison on gold dev-test, `evals/results/2026-11-23-f2-dev-test`, logged at commit f90a26a with a clean tree. The commit on main that carries this file is tagged `week11-release`. Dev data only: no holdout number appears here (D-008).

**Since Dec 4, sections 1 and 2 are superseded for read 2.** Card F3's rule switched auto-approval off (D-064). Read 2 ran the frozen pipeline with stage 2 advisory and no veto: the veto was never built or run on dev (read 2's pre-registration, settlement 5). Its results are `evals/results/2026-12-04-read-2` (#90). The tagged text below stays as it was presented.

## 1. The release candidate: the zero-shot NLI baseline

| | |
|---|---|
| **Row** | Card F2's baseline (F2/baseline, Track A), frozen at the row freeze (Nov 19) |
| **Model file** | `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli` @ `b3546ea6` (pinned as `nli_large` in `policylens/local_models.py`). There is no trained file |
| **Settings** | Premise: the quote with one sentence on each side; hypothesis: the claim; argmax. Chosen on validation only, in the Nov 17 trials |
| **Commit** | f90a26a |
| **Role** | Stage 2 runs **advisory** (card F2, field 11): it can send a case to a nurse, and never approves one on its own word. The baseline runs as the **veto** |

**Why the rule chose it** (card F2, field 10, fixed on Oct 25):
- **No row is eligible.** Each falls short of a support-precision Wilson lower bound of 0.95, at its median seed:

  | Row | Support precision | Lower bound | Storyboard B slice caught |
  |---|---|---|---|
  | Baseline, zero-shot NLI | 178/247 = 0.721 | 0.662 | 34 of 35 |
  | Classical, logistic regression (1 of 3 seeds) | 209/260 = 0.804 | 0.751 | 34 of 35 |
  | Deep, fine-tuned DeBERTa-v3-base | 257/301 = 0.854 | 0.809 | 23 of 35 |
  | Foundation, the Inkling judge | 253/381 = 0.664 | 0.615 | 21 of 35 |

- **So the fallback applies:** stage 2 is advisory, and the best near-miss catcher runs as the veto. The baseline and the classical row tie at 34 of 35 (McNemar p = 1.00), and the tie goes to the simpler row. Both catch more near-misses than deep (p = 0.003) and the judge (p = 0.001).
- **Reproduce it:** `docs/specs/f2-comparison.md`, on the Track C machine.

## 2. Read 2's pre-registration settles stage 2's mode (C12.1)

- The pipeline as logged on dev-test (`evals/results/2026-11-23-pipeline-dev-test`, 9d02944) gates with verifier v1 (D-056).
- That verifier's dev-test disagreement with gold is 0.101, just over the specification's 10% line (Appendix A §2, F2), past which stage 2 becomes advisory.
- Read 2's pre-registration records whether read 2 runs stage 2 advisory, with this release's veto.

## 3. Complete the classical row

Its 3 seeds, so it is no longer preliminary (today: one weights file, 1 run).

## 4. Tag every slice error

Two members tag every slice error (card F2, field 9). Each new mechanism joins the failure taxonomy (B14.1).

## 5. Keep the live review report warm for the Showcase (A11.2, A13.1)

- **Live:** https://policylens.icyriver-f9328f3b.northcentralus.azurecontainerapps.io, the silver `-d059` run, without live decisions (D-018, D-062).
- On Showcase day (Dec 8), the host reruns the deploy with `-MinReplicas 1` beforehand (`docs/specs/deploy.md`), so a stranger can review a case without a cold start (acceptance criterion 9).

## Dropped

**Retuning any row on dev-test.** The rows stay frozen: changing one after seeing these numbers would void the comparison.

## Known limits

- **F3 on the same 40 gold dev-test cases approves none,** where gold would approve 9. So there are no false approvals, and no automation yet.
- **By group, the slice is too small to estimate** (35 near-misses):
  - slide 4 breaks it down by the model card's factors, and the learned rows fail most on patients under 65 (Track B);
  - by criterion, the same rows miss most of C15's near-misses (Track C).

  Neither breakdown is a logged run yet (B11.1), and every group is small, so these are directions, not estimates.
- **Deep's slice catch rate swings by seed** (0.610 ± 0.135 over 3 seeds).
