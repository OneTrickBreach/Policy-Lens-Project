# Release plan

**Status (Dec 9, 2026): v1, final, for the final report.** Sections A to D below are the release as it stands after holdout read 2. The Week 11 plan follows them unchanged, as it was presented and tagged (`week11-release`). The promotion gate's per-group conditions were set on Dec 9, after every result was in, so they bind any next version, never this one (D-067).

## A. What ships

- **The system:** PolicyLens as frozen (`pipeline-v4`, tree v1), with verifier v1 (`policylens-verifier-v1/lr3e-05-won-e5-s20261030@6d3664b6333a`, the `verifier-v1` release asset) and **stage 2 advisory: auto-approval off** (D-064, Amendment 4). The model card is `MODEL_CARD.md`.
- **The commits:** `week13-demo` (23ff01f) for the demo; `final-report` for the report.
- **Not shipped:** the Week 11 plan's baseline veto (§1 below). It was never built or run on dev, and read 2 ran without it (its pre-registration, settlement 5).

## B. The release stages

| Stage | Audience | What runs | Status |
|---|---|---|---|
| 0. Offline evaluation | the team, the originator, the instructor | logged runs on dev; two pre-registered holdout reads | **done:** read 2, Dec 4 |
| 1. The review report on synthetic cases | the instructor, the class, anyone with the URL | the advisory run on 40 silver validation cases: decisions read-only and no live decisions; overrides are logged, with no sign-in (`docs/specs/deploy.md`) | **live** since Nov 23. Advisory since Dec 4. The gate label since Dec 7: image `23ff01f7e0b1`, the `week13-demo` commit, revision 5, deployed 21:36 UTC, after #94. Deleted by Dec 22 (E14.2) |
| 2. An advisory pilot | a health plan's UM nurses, in shadow mode beside their own review | live decisions on their charts, auto-approval off, every override logged | **not reached.** It needs real-data governance, a clinician-reviewed gold set and a local or contracted extractor |
| 3. Gated auto-approval | the same nurses, with a random sample of auto-approvals audited | stage 2 gating clear cases | **not reached.** It needs the promotion gate below |

## C. The promotion gate (to stage 3)

All of these, on a test set no row was tuned on, gold and silver apart:
- **Card F2's rule (field 10):** support precision's Wilson lower bound ≥ 0.95 on at least 250 pipeline spans, disagreement with gold ≤ 0.10, support recall ≥ 0.80 and ECE ≤ 0.10.
- **Card F3's rule (field 10):** no false approval and escalation precision ≥ 0.70 in each pool of at least 40 cases; no present red flag sent to a records request; acceptance criterion 5 on every T1 copy.
- **Per group, where Week 9 found a gap** (B11.1, `docs/specs/stratified-tables.md`):
  - **every near-miss template family with at least 10 pairs** catches at least 0.80 of its near-misses. On dev-test, `TX F-NOPLAN` (13 pairs) was 3/13 at the deployed seed;
  - **red-flag-present cases:** disagreement with gold ≤ 0.10 on at least 100 spans from at least 20 cases, so a few charts can't meet the span floor alone. On dev-test it was 17/109 = 0.16 at the median seed, on spans from only 7 cases;
  - **age band and sex:** no group's catch rate more than 0.15 below the overall, with at least 10 pairs per group. A group with fewer can't be judged, and gets more test cases before the gate is read.
- **To certify the 5% false-approval bound** on 200 silver cases: at least 73 approvals with none false (D-045).

## D. The rollback, and its rehearsal log

- **When:** a promotion-gate metric fails on the monthly gold audit, a retraining trigger fires (`MONITORING.md` §3), or any false approval is confirmed.
- **What:** stage 2 goes advisory, so nothing auto-approves and every case reaches a nurse with the same rules and quotes. For the review service that is one setting: the run it serves (`--run` locally, `-Run` on Azure). For live decisions, the served run's stage-2 mode (A13.1).
- **The known input:** validation case `lbp-72e6d83fb4`, which Week 11's gated system approved.

| Date | Where | Before | After | Time taken |
|---|---|---|---|---|
| Dec 4 | Azure, production (the host's redeploy, image `f5f3bc7a78c4`) | the gated `-d059` run, one case approved | the advisory run: `/health` reads `"stage2_mode": "advisory"`, and no case shows as approved | not timed |
| Dec 7–8 | the Track C machine: the recorded demo, played at the Dec 8 showcase | `lbp-72e6d83fb4`: "Approved", "Auto-approval gate: 0.32, clears 0.32" | "For a nurse", "Auto-approval gate: 0.32, off" | not timed |
| Dec 9 | the Track C machine, at `23ff01f`, local service on one port | `lbp-72e6d83fb4`: "Approved", "Auto-approval gate: 0.32, clears 0.32", 10 quotes shown | "For a nurse", "Auto-approval gate: 0.32, off", the same 10 quotes; `/health` reads the advisory run | **2.1 s**, from stopping the gated service to the advisory page served |

On Azure, the switch is a redeploy with `-Run` (`docs/specs/deploy.md`: about 10 minutes the first time, and an update reuses what exists). That has not been timed.

---

# Release plan (Week 11), as presented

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
