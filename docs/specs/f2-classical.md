# Card F2's classical row: a logistic regression as the stage-2 scorer (F2/classical, Track B)

**Status (Nov 16):** Trials and operating point done on validation, after Track C's revised hook (main `6d0b736`); ready to freeze. Dev-test isn't read (D-042).
- **Files:** the code is `policylens/classical/f2.py`, and the chosen model is `policylens/classical/models/f2_classical.v1.json`. The trials' full record is `f2_trials.v1.json` beside it.
- **The operating point** is recorded in `policylens/operating_points/F2-classical.json` (frozen with this row; #57), with its curve in `evals/results/2026-11-16-c10.2-risk-coverage-classical-f2-v1/`.

## What it is

- **Card F2, field 3.** An L2 multinomial logistic regression (`classical/logreg.py`, numpy only) on (premise, claim) pair features. It is used as a stage-2 scorer.
- **The scorer** is a plain NLI scorer (`verify.nli.NLIScorer`): `name` and `probs(pairs)`, giving {entailment, neutral, contradiction} per pair. The verdict table in `verify/support.py` applies the stance after, as for DeBERTa. Track C's hook loads it (`docs/specs/eval.md`, "Other rows' models"):

  ```bash
  uv run python scripts/validate_stage2.py --pool gold --unblinded ishan --name gold-classical-f2 \
      --scorer policylens.classical.f2:scorer --scorer-arg policylens/classical/models/f2_classical.v1.json
  ```

  The hook names it `classical-f2-v1@f8985e20270d`, from the model file's SHA-256. The chosen point and seed are in the file.
- **Features,** all from the pair's own text:
  - TF-IDF word n-grams of the premise (`classical/tfidf.py`). The vocabulary comes from training premises only: words or word pairs in at least 2, at most 5,000;
  - the claim–premise TF-IDF cosine;
  - word overlap with the claim, and the Jaccard over content words;
  - negation (`classical/negex.py`): cue counts, the share of the premise in a scope, and the share of the claim's words in the premise that sit inside a scope;
  - durations (`classical/durations.py`): the longest stated duration against the claim's requirement, "ago", and vague durations. Weeks enter as log(1 + weeks);
  - cue words from the **train** templates only (`TRAIN_CUES`, each naming its template; a test checks that every one is a train template);
  - one indicator per training claim.

  2,591 features in all.
- **The stance isn't a feature.** The card lists it, but a plain NLI pair has no stance; the verdict table applies it. This is a deviation from card F2, field 3, which `docs/specs/eval.md` records too.

## Data and selection: F2/deep's, so the two rows differ in the model only

- **Training pairs:** `train.verifier_data.training_pairs(train cases, silver, tree, seed=s)`, for each of `finetune.SEEDS`. Per seed: 463 entailment, 259 contradiction and about 998 neutral pairs, 734 of them hard negatives; 48 onset spans are left to the code check (D-043).
- **Context width:** width 0, as F2/deep (D-057).
- **Selection pairs:** `silver_pairs` on validation's 40 silver cases: 405 pairs (199 entailment, 106 contradiction, 100 neutral).
- **The rule** is `train.finetune.select(runs, simpler=f2.simpler)`: the best mean silver-validation macro-F1 over the three seeds, then that point's median seed.
  - **Ties** go to unigrams, then no weighting, then the smaller C (the stronger penalty), which is card F2's "ties go to the simpler candidate". A test checks it.
  - Re-run with this key after the revised hook, it gives the same choice and a byte-identical model file.
- **Deterministic.** The fit starts at zero and takes 2,000 accelerated gradient steps. Randomness comes only from the hard-negative seeds. See "Convergence" below.

## The 12 trials (card F2, field 5: C × class weight × n-grams)

Silver-validation macro-F1 per seed, in the order 20261030 / 20261031 / 20261032:

| Point | s…030 | s…031 | s…032 | Mean | Rank |
|---|---|---|---|---|---|
| C0.1-none-ng1 | 0.8180 | 0.8279 | 0.8259 | 0.8239 | 11 |
| C0.1-none-ng2 | 0.7995 | 0.8131 | 0.8175 | 0.8100 | 12 |
| C0.1-bal-ng1 | 0.8735 | 0.8753 | 0.8757 | 0.8748 | 9 |
| C0.1-bal-ng2 | 0.8719 | 0.8685 | 0.8685 | 0.8696 | 10 |
| C1-none-ng1 | 0.9170 | 0.9034 | 0.9159 | 0.9121 | 8 |
| C1-none-ng2 | 0.9198 | 0.9095 | 0.9136 | 0.9143 | 7 |
| C1-bal-ng1 | 0.9368 | 0.9365 | 0.9336 | 0.9356 | 6 |
| C1-bal-ng2 | 0.9385 | 0.9359 | 0.9354 | 0.9366 | 5 |
| C10-none-ng1 | 0.9463 | 0.9457 | 0.9524 | 0.9481 | 2 |
| C10-none-ng2 | 0.9442 | 0.9375 | 0.9401 | 0.9406 | 4 |
| C10-bal-ng1 | 0.9530 | 0.9482 | 0.9400 | 0.9471 | 3 |
| **C10-bal-ng2** | 0.9595 | 0.9532 | **0.9559** | **0.9562** | **1** |

**Chosen: C = 10, balanced class weight, n-grams 1–2, seed 20261032** (the median of the point's three seeds).
- The best point sits at the grid's edge (the largest C). The card fixes the grid, so it isn't extended.
- The run took 2.4 CPU-minutes, against the card's budget of 1 CPU-hour.

## The operating point (D-055's rule)

`scripts/risk_coverage.py --scorer policylens.classical.f2:scorer --scorer-arg <the model file>`, from clean commit `be5a92f`. PolicyLens runs in gate mode on validation's silver and gold suites, with retrieval and extraction replayed and this scorer as stage 2. The rule is the lowest threshold at which neither pool has a false approval.

| | Would approve | False among them | Labels approve |
|---|---|---|---|
| Silver validation | 1 | 0 | 12 |
| Gold validation | 0 | 0 | 13 |

**Recorded: 0.3161375661375661**, under `classical-f2-v1@f8985e20270d`, in `policylens/operating_points/F2-classical.json`. It approves that one silver case, correctly.
- **The same value as F2/deep's point** (`verifier-v1`), from the same single silver case. That case's weakest link is a confidence component other than stage 2's score, so the scorer doesn't move it.
- **Stage 2 isn't what limits approvals here.** Under either verifier, only one validation case would approve at all, before any threshold.

## The check on gold validation (not a selection input)

Gold validation chose nothing. These figures come from Track C's C9.3 measurement through the hook (`validate_stage2.py --scorer --scorer-arg`, 644 gold spans on gating leaves, `--unblinded ishan`), re-run from clean commit `1d05752`, with F2/deep (C10.3's `verifier-v1`) beside it:

| Gating leaves | F2/classical | F2/deep (D-056) |
|---|---|---|
| Disagreement with gold support labels | 55/644, 0.085 [0.066, 0.110] | 51/644, 0.079 [0.061, 0.103] |
| False acceptance | 6/164, 0.037 [0.017, 0.078] | 16/164, 0.098 [0.061, 0.153] |
| False rejection | 49/480, 0.102 [0.078, 0.132] | 35/480, 0.073 [0.053, 0.100] |
| Silver validation, disagreement | 29/580, 0.050 | 6/580, 0.010 |

- Silver validation chose the settings, so its row isn't out of sample.
- The runs are logged in a separate PR, which Track C reviews and merges.
- Calibration (Platt scaling on validation, then ECE and Brier on dev-test) is F2's comparison under C11.1, not this row's.

## Convergence (`python -m policylens.classical.convergence f2`)

@@The rule,@@ fixed before any row was measured: the final gradient norm is at most 1e-3 of the norm at zero weights, and the objective moves by less than 1e-6 of itself over the last 100 steps. The refit of the chosen point equals the frozen weights.

At the chosen class weight, n-grams and seed (balanced, 1–2, 20261032):

| Fit | Final gradient norm (× start) | Objective change, last 100 steps | Objective | Converged |
|---|---|---|---|---|
| C0.1-bal-ng2 | 1.0e-06 (2.3e-06) | 9.2e-11 | 0.5431 | yes |
| C1-bal-ng2 | 3.5e-05 (7.8e-05) | 1.3e-07 | 0.2972 | yes |
| @@C10-bal-ng2 (chosen)@@ | 6.1e-05 (1.3e-04) | 5.5e-06 | 0.1411 | @@no,@@ by the objective: 3.9e-5 of itself |

- @@The gradient passes; the objective doesn't, yet.@@ At 4,000 steps the chosen point meets the rule (8.3e-7 of the objective).
- @@Run longer, nothing changes.@@ Refit with 4,000, 8,000, 16,000 and 32,000 steps, it labels all 405 silver-validation pairs exactly as the 2,000-step fit does, with macro-F1 0.9559 each time. The objective falls by 1.1e-5 in all.
- @@So the frozen model is a 2,000-step fit,@@ a hair short of the L2 optimum, with the same validation predictions.

## The row freeze

- **Files:**
  - `policylens/classical/f2.py`, `tfidf.py`, `negex.py`, `durations.py`, `logreg.py`;
  - `policylens/classical/models/f2_classical.v1.json`;
  - `policylens/operating_points/F2-classical.json`: the operating point.

  The model file holds the chosen settings, the weights, the TF-IDF vocabulary and the claims. The trials record isn't a row file: it is the record of how the model was chosen. The operating point is `policylens/operating_points/F2-classical.json`, under the weights' hash; `decide/thresholds.py`, frozen with F3/policylens, holds only PolicyLens's own points and isn't touched.
- **Leak check** (`labels/exposure.py`, Nov 18, with the operating-point file): no exposed-only phrase in any of the seven files. A person from another track judges it at the freeze PR.
- **Selecting this row** would add a verifier the specification doesn't name, so it would need a signed amendment before it gates approvals (card F2, field 10).
