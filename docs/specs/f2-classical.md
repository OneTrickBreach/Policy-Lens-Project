# Card F2's classical row: a logistic regression as the stage-2 scorer (F2/classical, Track B)

**Status (Nov 15):** Trials done on silver train and validation; ready to freeze. Dev-test isn't read (D-042). The code is `policylens/classical/f2.py`, and the chosen model is `policylens/classical/models/f2_classical.v1.json`. The trials' full record is `f2_trials.v1.json` beside it.

## What it is

- **Card F2, field 3.** An L2 multinomial logistic regression (`classical/logreg.py`, numpy only) on (premise, claim) pair features. It is used as a stage-2 scorer.
- **The scorer** is a plain NLI scorer (`verify.nli.NLIScorer`): `name` and `probs(pairs)`, giving {entailment, neutral, contradiction} per pair. The verdict table in `verify/support.py` applies the stance after, as for DeBERTa. Track C's hook loads it (`docs/specs/eval.md`, "Other rows' models"):

  ```bash
  uv run python scripts/validate_stage2.py --pool gold --unblinded ishan --name gold-classical-f2 \
      --scorer policylens.classical.f2:scorer          # the frozen model file by default
  ```

  Its name is `classical-f2-v1/<point>-s<seed>@<first 12 of the model file's SHA-256>`.
- **Features,** all from the pair's own text:
  - TF-IDF word n-grams of the premise (`classical/tfidf.py`). The vocabulary comes from training premises only: words or word pairs in at least 2, at most 5,000;
  - the claim–premise TF-IDF cosine;
  - word overlap with the claim, and the Jaccard over content words;
  - negation (`classical/negex.py`): cue counts, the share of the premise in a scope, and the share of the claim's words in the premise that sit inside a scope;
  - durations (`classical/durations.py`): the longest stated duration against the claim's requirement, "ago", and vague durations. Weeks enter as log(1 + weeks);
  - cue words from the **train** templates only (`TRAIN_CUES`, each naming its template; a test checks that every one is a train template);
  - one indicator per training claim.

  2,591 features in all.
- **The stance isn't a feature.** The card lists it, but a plain NLI pair has no stance; the verdict table applies it.

## Data and selection: F2/deep's, so the two rows differ in the model only

- **Training pairs:** `train.verifier_data.training_pairs(train cases, silver, tree, seed=s)`, for each of `finetune.SEEDS`. Per seed: 463 entailment, 259 contradiction and about 998 neutral pairs, 734 of them hard negatives; 48 onset spans are left to the code check (D-043).
- **Selection pairs:** `silver_pairs` on validation's 40 silver cases: 405 pairs (199 entailment, 106 contradiction, 100 neutral).
- **The rule** is `train.finetune.select`: the best mean silver-validation macro-F1 over the three seeds, then that point's median seed.
  - `select` breaks ties by DeBERTa's grid keys: fewer epochs, no weighting, a lower learning rate. For this grid, each run records the n-gram range as `epochs`, the class weight as `class_weighting` and C as `lr`. A tie therefore goes to unigrams, no weighting and the stronger penalty, which is card F2's "ties go to the simpler candidate". A test checks it.
- **Deterministic.** The fit starts at zero and takes 2,000 accelerated gradient steps. Randomness comes only from the hard-negative seeds. For the chosen point, 8,000 steps change the objective by 1e-5, and its validation F1 not at all.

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
- The run took 3.4 CPU-minutes, against the card's budget of 1 CPU-hour.

## The check on gold validation (not a selection input)

Gold validation chose nothing. These figures come from Track C's C9.3 measurement through the hook (`validate_stage2.py --scorer`, 644 gold spans on gating leaves, `--unblinded ishan`), with F2/deep (C10.3's `verifier-v1`) beside it:

| Gating leaves | F2/classical | F2/deep (D-056) |
|---|---|---|
| Disagreement with gold support labels | 55/644, 0.085 [0.066, 0.110] | 51/644, 0.079 [0.061, 0.103] |
| False acceptance | 6/164, 0.037 [0.017, 0.078] | 16/164, 0.098 [0.061, 0.153] |
| False rejection | 49/480, 0.102 [0.078, 0.132] | 35/480, 0.073 [0.053, 0.100] |
| Silver validation, disagreement | 29/580, 0.050 | 6/580, 0.010 |

- Silver validation chose the settings, so its row isn't out of sample.
- The run folders are in the scratchpad only, not `evals/results/` (Track C's). Track C may re-log them.
- Calibration (Platt scaling on validation, then ECE and Brier on dev-test) is F2's comparison under C11.1, not this row's.

## The row freeze

- **Files:**
  - `policylens/classical/f2.py`, `tfidf.py`, `negex.py`, `durations.py`, `logreg.py`;
  - `policylens/classical/models/f2_classical.v1.json`.

  The trials record isn't a row file: it is the record of how the model was chosen.
- **Leak check** (`labels/exposure.py`, Nov 15): no exposed-only phrase in any of the six files. A person from another track judges it at the freeze PR.
- **Selecting this row** would add a verifier the specification doesn't name, so it would need a signed amendment before it gates approvals (card F2, field 10).
