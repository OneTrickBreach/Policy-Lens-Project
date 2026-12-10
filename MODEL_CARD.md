# Model card: PolicyLens with verifier v1

**Status (Dec 9, 2026): final, for the final report (C14.1).** It describes the system as frozen and as read at holdout read 2: the PolicyLens pipeline, with its one trained part, the stage-2 verifier v1. Every number comes from a committed run, named beside it. Gold and silver are always reported apart, and every proportion carries its Wilson 95% interval. The format follows Mitchell et al. (2019), "Model cards for model reporting".

## 1. Model details

- **What it is.** Decision support for prior authorization of lumbar spine MRI, against Medicare's LCD L34220 v40. For each of the 10 leaves of the frozen criteria tree v1, it cites the chart sentence that decides it, checks the citation twice, and walks the tree to one of three outcomes: `AUTO_APPROVE`, `ESCALATE` or `INSUFFICIENT_DOCUMENTATION`. **It has no denial outcome** (D-001). **Auto-approval is off** (D-064): every case goes to a nurse, or gets a records request when only non-red-flag criteria are undocumented.
- **The parts, as frozen** (`evals/results/2026-11-23-pipeline-dev-test/config.json`, `pipeline-v4`):

  | Part | What runs | Trained by us? |
  |---|---|---|
  | Retrieval | BM25 and `BAAI/bge-m3`, fused by reciprocal rank; `BAAI/bge-reranker-v2-m3` orders the top 5 (D-039) | no |
  | Span extraction | `nvidia/nemotron-3.5-lightning:free` on OpenRouter, prompt `extract-v3`, three samples per case (Amendment 3, D-058) | no |
  | Stage 1 | the quote must match this patient's chart word for word at its offsets (`docs/specs/verify-span.md`) | no: code |
  | Stage 2 | **verifier v1**, below, prompt `support-v1`, **advisory** | **yes** |
  | Aggregation | the tree walk and routing rules v1 (D-054), with the onset check on temporal leaves (D-043) | no: code |
  | Confidence | structural confidence v1: the minimum of its components, never a model's self-report (D-005, D-055) | no: code |

- **Verifier v1** (C10.3, D-056): `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` at `6f5cf0a2`, fully fine-tuned with one linear head and class-weighted cross-entropy. The deployed checkpoint is `policylens-verifier-v1/lr3e-05-won-e5-s20261030@6d3664b6333a`: learning rate 3e-5, class weighting on, 5 epochs, best at epoch 4, seed 20261030, the median of its point's three seeds on silver validation. Its weights are the `verifier-v1` release asset, with their SHA-256 in `data/data_version.json`.
- **What its score means.** For a span cited as supporting, the score is the model's softmax probability of entailment of the criterion's claim; for a refuting span, of contradiction (`policylens/verify/support.py`). The verdict is the most probable class (`argmax`). **It is not a calibrated probability, and it can't be compared with another verifier's score:** on gold dev-test its ECE after the Platt scaling fit on validation is 0.069 (card F2, field 8), and the operating point for gating, 0.3161, was set on this score alone (D-055). The review pages show it as check 2's number.
- **Developed by** the CS6170 AI Capstone team, Fall 2026 (Track C: models, verification and evaluation). **License:** to be chosen before the repository is made public (A14.1).

## 2. Intended use

- **Primary use:** a utilization-management nurse reviewing a synthetic lumbar spine MRI request reads each rule's policy clause beside its quote and the two checks, and makes the decision. Overrides are logged with a reason (`docs/specs/review-report.md`).
- **Also:** a reproducible benchmark for checking evidence citations against a coverage policy, per criterion.
- **Out of scope:**
  - **any denial,** or any input to one;
  - **real patient data,** or any clinical deployment: no clinician reviewed the labels, and the charts are synthetic;
  - **automated approval:** no candidate met the decision rules (D-064);
  - another policy, service or version of the LCD: the tree is pinned to v40 by hash;
  - claims about real-world subgroup disparity: the demographics are Synthea's draws.

## 3. Factors

The groups the evaluation reports (Week 9; `docs/specs/stratified-tables.md`):
- **the patient:** age band (65+ and under 65), sex, and red flag in gold (present, doubtful, absent);
- **the evidence:** where the quote sits (visit note, prior visit note, PT progress note, rendered record, MRI order);
- **the difficulty:** the planted injection, and the near-miss template family.

**Race isn't measurable:** the synthetic cases carry no race or ethnicity. **Not represented at all:** in the datasheet's words (§7), "fragmented care, outside-clinic records and faxes never occur", and the notes are written by one LLM, not by clinicians.

## 4. Metrics

| Metric | What it measures | Target (Appendix A §4) |
|---|---|---|
| Support precision | Of the citations stage 2 passes as supporting, the share gold confirms | ≥ 0.95, as the Wilson lower bound |
| Near-miss catch rate | Of the planted near-misses, the share not judged `ENTAILED` (card F2's slice) | reported; the rule's tie-breaker |
| Disagreement with gold | Gating gold spans where the verdict and the person's support label differ (C9.3) | ≤ 0.10 to gate approvals |
| Support recall | Gold-`ENTAILED` gating spans judged `ENTAILED` | ≥ 0.80 (card F2's floor) |
| ECE | Calibration after the Platt fit on validation | ≤ 0.10 |
| Escalation precision | Of the cases sent to a nurse, those the labels show with a criterion unmet, needing judgment or in conflict | ≥ 0.70 (the headline, Amendment 4) |
| Evidence recall | The gold evidence spans it cites | ≥ 0.85 (the headline) |
| Span validity | Surviving quotes that are word for word in the chart | 1.00 (the headline) |
| Coverage, false-approval rate | Auto-approved cases, and the share gold doesn't approve | reported; the 5% bound is **not certified** while auto-approval is off |

A false approval reaches no reviewer, and a false hold reaches a person. So the rules score the precision of `ENTAILED` and cap false approvals, rather than maximizing accuracy (card F2 and card F3, field 6).

## 5. Evaluation data

- **Dev-test** (the out-of-sample split, scored once per row after the row freeze, Nov 19): 40 gold and 40 silver cases.
  - **What card F2 scores on gold** (`evals/results/2026-11-23-f2-dev-test`): 871 distinct (claim, quote) pairs. They are the union of three sets: every stage-1-verified quote in the frozen pipeline's run, the 549 settled gold spans, and the 35 planted near-misses its slice scores. Each pair is a quote read against its criterion's claim.
    - Support precision is read on the pipeline's quotes.
    - Disagreement and support recall are read on the gold spans.
    - The catch rate is read on the near-misses.
  - **Exposure before the freeze** (D-042): 20 of the 40 gold dev-test charts were read by labelers in round 1, before their rows froze. No manifest, score or error was seen. Each row's frozen files were leak-checked against those 20 charts before dev-test was scored (`docs/specs/dev-test-exposure.md`). `scripts/results_table.py` prints D-042's split by row, with card F2's rows at their median seed. On the exposed charts each row's owner read, support precision was:
    - baseline 16/23 = 0.70, against 98/132 = 0.74 on the 20 unexposed cases;
    - classical 29/33 = 0.88, against 112/137 = 0.82;
    - deep (median seed `s20261032`, not the deployed `s20261030`) 56/69 = 0.81, against 138/160 = 0.86;
    - foundation 55/88 = 0.62, against 134/202 = 0.66.

    Three rows do slightly worse on their owners' charts and the classical row slightly better. Each owner-read group is 5 or 10 cases, too few to tell a leak from noise.
- **The adversarial pool** (B10.1, D-060): 42 copies of 17 dev-test sources, made by code.
  - 39 of them have a record removed: the conservative-care record (9, T1), the outside prior imaging (17, T2) or the clinical question (13, T3).
  - The other 3 are "doesn't over-ask" copies, which keep the order's question and have nothing removed.
  - Before scoring, the rule fixed before labeling dropped the 7 copies whose gold outcome isn't their transform's expected one. That leaves 35 scored: T1 8, T2 15, T3 10, over-ask 2.
- **The holdout,** read twice under merged pre-registrations, by a person: 40 gold and 200 silver cases (read 2, `evals/results/2026-12-04-read-2`, at `50d5f96`). Automated tools read only its `config.json` and `metrics.json`.

## 6. Training data

- **Silver train only:** 120 cases, labeled by rule from the generator's manifests, with retrieval-mined hard negatives. At the deployed seed: 1,720 pairs (463 entailment, 259 contradiction, 998 neutral; 734 hard negatives). **No gold label is used in training.**
- **Selection** on 405 silver validation pairs: card F2's 12-point grid × 3 seeds, 36 runs in 0.46 GPU-hours on one RTX 5070 Ti (`evals/results/2026-11-15-c10.3-verifier-v1`). Silver validation macro-F1 at the deployed seed: 0.979. **That number doesn't transfer to gold.** On gold dev-test the same seed disagrees with people on 0.101 of gating spans (below). Silver labels record what the generator meant, not what a reader finds in the text (datasheet §5.1), and the verifier learned from silver alone.
- **Templates are disjoint across partitions,** so the verifier is tested on near-miss phrasings it never trained on.

## 7. Quantitative analyses

**Card F2: the verifier against the other three candidates, on gold dev-test** (`scripts/results_table.py` rebuilds this from the logged verdicts). Mean ± SD over seeds; the rule reads each row at its median seed:

| Row | Seeds | Support precision | Slice catch (n = 35) | Disagreement | Support recall | ECE |
|---|---|---|---|---|---|---|
| Baseline: zero-shot DeBERTa-v3-large | 1 | 0.721 | 0.971 | 0.341 | 0.622 | 0.074 |
| Classical: logistic regression (preliminary) | 1 | 0.804 | 0.971 | 0.217 | 0.753 | 0.101 |
| **Deep: verifier v1** | 3 | **0.851 ± 0.011** | 0.610 ± 0.135 | 0.082 ± 0.018 | 0.935 ± 0.024 | 0.064 ± 0.011 |
| Foundation: Inkling Small judge | 3 | 0.674 ± 0.009 | 0.619 ± 0.033 | 0.136 ± 0.003 | 0.918 ± 0.005 | 0.054 ± 0.001 |

- **The deployed seed** (`s20261030`): support precision 256/305 = 0.839 [0.794, 0.876], slice catch 25/35 = 0.714 [0.549, 0.837], disagreement 55/543 = 0.101 [0.079, 0.130], support recall 418/458 = 0.913.
- **No row is eligible** under card F2's rule: every support precision's Wilson lower bound is below 0.95 (deep's median seed: 257/301 = 0.854 [0.809, 0.889]). So stage 2 is advisory (field 11).

**The system, as reported** (holdout read 2, advisory, the pre-registered mode):

| Metric | Gold (40 cases) | Silver (200 cases) | Target |
|---|---|---|---|
| Span validity | 505/505 = 1.000 [0.992, 1.000] | 2527/2527 = 1.000 [0.998, 1.000] | 1.00: **met** |
| Support precision | 196/295 = 0.664 [0.609, 0.716] | 1281/1457 = 0.879 [0.861, 0.895] | 0.95: not met |
| Evidence recall | 183/333 = 0.550 [0.496, 0.602] | 1172/2290 = 0.512 [0.491, 0.532] | 0.85: not met |
| Escalation precision | 11/40 = 0.275 [0.161, 0.428] | 58/186 = 0.312 [0.250, 0.382] | 0.70: not met |
| Coverage | 0/40 | 0/200 (14 records requests) | reported |
| Near-miss catch rate | not computed on the gold pool | 24/32 = 0.750 [0.579, 0.867] | reported |

- **With the gate on instead** (reported beside it): gold 1 approval and silver 2, none false. **B1**, the plain LLM pipeline, approves 7 gold cases (5 false) and 31 silver (17 false).
- **On dev-test** (`2026-11-23-pipeline-dev-test`): gold support precision 0.839 and silver 0.843, evidence recall 0.533 and 0.526, escalation precision 19/39 = 0.487 and 13/36 = 0.361, no approval. With stage 2 off, gold support precision falls to 0.51 and one false approval gets through (C11.1's ablation, `docs/specs/stage2-ablation.md`).

**By group** (B11.1, gold dev-test; descriptive, since groups overlap and pairs cluster in cases; groups under 10 pairs are small):
- **Near-miss catch by family is the main finding.** The deployed seed catches every near-miss outside one family (22/22) and 3 of 13 in `TX F-NOPLAN`, sentences that mention a treatment where no plan is made (`2026-12-01-b11.1-stratified-dev-test-r2`).
- **The age gap is that family.** At the median seed, deep catches 5/10 under 65 against 18/25 at 65+, but 6 of the 10 under-65 near-misses are `F-NOPLAN`, and within the family the age bands don't differ (2/6 and 2/7). The sex gap is the same mix (10 of 21 female near-misses are `F-NOPLAN`, against 3 of 14 male).
- **Red flags are harder:** where gold has a red flag, the median seed disagrees with gold on 17/109 spans, against 24/401 without (7 cases only).
- **Where it disagrees:** 26 of the median seed's 44 disagreements are on quotes the labelers marked and the generator didn't plant.

**Robustness** (A12.1, silver validation, `docs/specs/robustness.md`): typos and reformatting change no more statuses than two draws of the same prompts do (106 and 90, against 97 of 400). Reordering sections is a hint above it (123). No arm gives a false approval, and span validity is 1.000 in every arm.

## 8. Ethical considerations

- **Who bears an error.** A false approval is never reviewed, so the rules cap it at zero on dev-test. With auto-approval off, every error costs a nurse's time instead. At read 2's escalation precision, most cases sent to a nurse turn out, by their labels, approvable or in need of records. That is the fallback's cost, and it is reported, not hidden.
- **A records request falls on the practice and the patient.** Patients whose care is spread across providers are missing from the data altogether, so how often they would get a wrongful records request is unmeasured.
- **Red flags always reach a person:** no present red flag on the dev-test slice went to a records request (card F3), and every approvable red-flag case is held for a nurse under the fallback.
- **Overtrust.** The review page shows "found word for word" and "does what it claims" as separate checks, each with its result, so a found quote isn't read as a met rule.
- **Data.** Synthetic only, with no PHI. Chart text goes to a free API endpoint that may keep prompts, which is acceptable only because the text is synthetic.

## 9. Caveats and recommendations

- **No clinician reviewed the labels** (D-020). Gold labels come from three non-clinicians against a written rubric, and the 40 gold holdout cases from one labeler (D-048).
- **The charts were written by one LLM,** from one prompt family, as a deliberate stress mix, not a health plan's case mix. Results on real charts are unknown.
- **The extractor is a free API model whose answers drift.** Two draws of the same prompts on one night differ on about a quarter of the statuses and 4 of 40 outcomes, and a draw on Dec 1 differs from the logged Nov 19 run on about a third (A12.1). The cache keeps logged runs reproducible; a rerun against the live endpoint won't match them.
- **Acceptance criterion 5 isn't met in general:** PolicyLens returns the expected records request on 2 of 8 conservative-care-removed copies, and escalates 5 (D-064, `docs/acceptance.md`).
- **The verifier misses most "no plan" near-misses** (3 of 13). The fix needs more such training pairs, which the silver train set doesn't have: its families differ, by design.
- **Unmaintained after Dec 15, 2026.** The models, endpoints and policy version are pinned as of then. Don't use it on a later LCD version without rebuilding the tree.
