# Card F3's classical row: a logistic regression per criterion (F3/classical, Track B)

**Status (Nov 17):** Trials, margin and operating point done on validation, after Track C's revised hook (main `6d0b736`) and its precisions on the margin rule (Nov 17); ready to freeze, but see the convergence section. Dev-test isn't read (D-042).
- **Files:** the code is `policylens/classical/f3.py`, and the chosen model is `policylens/classical/models/f3_classical.v1.json`. The record is `f3_trials.v1.json` beside them: every run, the selection and the margin curve.
- **The operating point** is recorded in `decide/thresholds.py`, with its curve in `evals/results/2026-11-17-c10.2-risk-coverage-classical-f3-v1/`.
- **Dates:** the selection rule was committed before any run on real data (`6a5e5ae`). The margin's rule was rewritten for the revised hook before its run (`a4fa796`), then corrected to Track C's precisions before its re-run (`e045626`).

## What it is

- **Card F3, field 3.** For each automatable leaf, an L2 multinomial logistic regression (`classical/logreg.py`, numpy only) gives `MET`, `NOT_MET` or `NOT_DOCUMENTED`. Track C's hook runs it (`baselines/classical.py`; `docs/specs/eval.md`, "Other rows' models"):

  ```bash
  uv run python scripts/run_eval.py classical --tree data/criteria/criteria_tree.v1.json \
      --cases data/cases/dev/validation.jsonl --pool gold --gold data/gold/dev.jsonl --unblinded ishan \
      --red-flags-file data/criteria/red_flags.v1.json --classical policylens.classical.f3:model \
      --classical-arg policylens/classical/models/f3_classical.v1.json --name classical-f3-validation-gold
  ```

  The hook names it `classical-f3-v1@12efdd3e5ebf`, from the model file's SHA-256, and its verdicts are `baseline:classical-f3-v1@12efdd3e5ebf` (D-025).
- **What it reads:** the leaf's top-k passages by BM25, with the leaf's retrieval query. This is the configuration B1 and PolicyLens share (`chunk_document`, `BM25Index`, `query_for`). Those are chunks of up to `MAX_CHARS`, not single sentences, so "the top-k sentences" (card F3) are the shared chunks here.
- **Features:**
  - TF-IDF word n-grams (1–2, at most 2,000) of the k passages together, with the vocabulary from that leaf's training passages only;
  - negation cue counts (`negex`);
  - durations against the leaf's requirement (`durations`);
  - flags from the structured record: log(1 + count) of each rendered resource kind, procedures that name therapy, and whether there's an imaging order.
- **What the hook gets back** (`read`):
  - **evidence:** the passage that, scored alone, pushes hardest towards the predicted status;
  - **`MET` or `NOT_MET`:** an accepted reading (SUPPORTS or REFUTES), scored with that status's probability. `NOT_DOCUMENTED` is no reading;
  - **on a red-flag leaf only** (card F3, "Uncertainty"), when the gap between its two likeliest statuses' probabilities is at most the margin: one reading the model doesn't accept, whatever its likeliest status, `NOT_DOCUMENTED` included, with the stance of its likeliest documented status. The hook makes that leaf `NEEDS_JUDGMENT` (D-054), so an uncertain red flag goes to a nurse, never to a records request (D-021). Only a leaf BM25 finds no passage for has no prediction, so no gap and no reading;
  - **JUDGMENT and UNRESOLVABLE leaves** (C13) get no reading; the hook sends them to judgment whatever.
- **Confidence** (the hook's `classical-confidence-v1`, card F3): the lowest predicted probability on the approval path, that is, the lowest `MET` probability among the satisfying path's leaves. Rule 5 applies the row's recorded threshold to it.
- **Training labels:** silver-train criterion labels. `NEEDS_JUDGMENT` units are left out, because the model predicts the three statuses only.

## Selection, fixed before any run

- **The 12 points:** C {0.1, 1, 10} × class weight {none, balanced} × k {3, 5}. Each runs on three bootstrap resamples of the 120 training cases (seeds `finetune.SEEDS`).
- **The score:** on validation's 40 silver cases, the mean over the 9 automatable leaves of the macro-F1 over the three statuses, with `NEEDS_JUDGMENT` units left out.
- **The rule:** `train.finetune.select(runs, simpler=f3.simpler)`, the best mean over the seeds, then its median seed. A tie goes to the smaller k, then no weighting, then the smaller C (the stronger penalty).

| Point | s…030 | s…031 | s…032 | Mean | Rank |
|---|---|---|---|---|---|
| C0.1-none-k3 | 0.5046 | 0.4720 | 0.4930 | 0.4898 | 12 |
| C0.1-none-k5 | 0.4956 | 0.5139 | 0.5054 | 0.5049 | 11 |
| C0.1-bal-k3 | 0.4655 | 0.5591 | 0.5093 | 0.5113 | 10 |
| C0.1-bal-k5 | 0.5048 | 0.5591 | 0.5310 | 0.5316 | 9 |
| C1-none-k3 | 0.5584 | 0.6098 | 0.5287 | 0.5656 | 6 |
| C1-none-k5 | 0.5192 | 0.5483 | 0.5349 | 0.5341 | 8 |
| C1-bal-k3 | 0.5252 | 0.6340 | 0.5702 | 0.5764 | 4 |
| C1-bal-k5 | 0.5465 | 0.6290 | 0.5308 | 0.5688 | 5 |
| C10-none-k3 | 0.5904 | 0.6060 | 0.5634 | 0.5866 | 3 |
| C10-none-k5 | 0.5301 | 0.5943 | 0.5258 | 0.5500 | 7 |
| C10-bal-k3 | 0.5841 | 0.6309 | 0.5860 | 0.6004 | 2 |
| **C10-bal-k5** | 0.5651 | 0.6629 | **0.5744** | **0.6008** | **1** |

**Chosen: C = 10, balanced class weight, k = 5, seed 20261032.**
- It beats C10-bal-k3 by 0.0004, which is well within the spread across seeds.
- The best point sits at the grid's edge (the largest C), and the card fixes the grid.
- Re-run after the revised hook, it gives the same choice and the same weights: only the margin and the red-flag list in the model file changed.
- The chosen run's macro-F1 per leaf:

| C2 | C4 | C5 | C6 | C8 | C9 | C10 | C12 | C15 |
|---|---|---|---|---|---|---|---|---|
| 0.616 | 0.523 | 0.786 | 0.349 | 1.000 | 0.444 | 0.459 | 0.511 | 0.481 |

- The trials and the margin curve took 2.1 CPU-minutes, against the card's budget of 1 CPU-hour.

## The margin, fixed before its run

@@The rule@@ (`a4fa796`, with Track C's four precisions of Nov 17 in `e045626`):
1. @@What it guards:@@ on red-flag leaves only, the smallest margin m at which no validation case whose labels mark a red-flag leaf `MET` or `NEEDS_JUDGMENT` is sent to `INSUFFICIENT_DOCUMENTATION`. That is D-021, and card F3's "a present red flag sent to INSUFFICIENT_DOCUMENTATION, which the gate holds at zero". A doubtful red flag counts too, since D-021 sends it to a nurse.
2. @@Each pool on its own labels, checked separately:@@ silver validation on silver labels, gold validation on settled gold (`data/gold/dev.jsonl`).
3. @@Uncertain at a gap at most m.@@ The candidates are 0, every top-two gap the model gives on validation's red-flag leaves, and 1. So the margin is a gap the model gave, as D-055's thresholds are confidences the system gave. @@A deviation from card F3,@@ which says "less than".
4. @@Uncertainty overrides the predicted status,@@ `NOT_DOCUMENTED` included (see "What the hook gets back").
5. @@The margin first, then the threshold.@@ The margin changes the would-be approvals; rule 5's threshold is then drawn on them by D-055's rule. Rule 5 only stops approvals, so it can't change a misroute.

@@Why a margin always exists:@@ raising it only turns red-flag readings into ones the model doesn't accept, and a red flag in doubt escalates. At 1, every red flag is in doubt.

@@The curve@@ (157 points, all in `f3_trials.v1.json`; would-be approvals are before rule 5):

| Margin | Red-flag misroutes: silver / gold | Would approve: silver / gold | False among them: silver / gold |
|---|---|---|---|
| 0 | 3 / 2 | 20 / 15 | 11 / 6 |
| 0.068 | 2 / 2 | 19 / 15 | 11 / 6 |
| 0.213 | 2 / 1 | 19 / 14 | 11 / 6 |
| 0.216 | 1 / 1 | 19 / 14 | 11 / 6 |
| 0.346 | 1 / 0 | 19 / 13 | 11 / 6 |
| @@0.8252@@ | @@0 / 0@@ | @@19 / 12@@ | @@11 / 6@@ |

**Chosen margin: 0.8252016636375776,** the gap of the silver red flag that keeps a misroute until then. It is high. The earlier rule ("less than", candidates nudged by 1e-9) chose the same decisions at 0.8252016646375776; only the recorded value and the model file's hash changed. At that margin most red-flag leaves are in doubt, so most cases escalate instead of getting a records request.

## The operating point (D-055's rule)

`scripts/risk_coverage.py --classical policylens.classical.f3:model --classical-arg <the model file>`, from clean commit `4f62b12`, after the margin. The rule is the lowest threshold at which neither validation pool has a false approval.

| Threshold | Approved: silver | Approved: gold | False: silver / gold |
|---|---|---|---|
| 0.432 (lowest) | 19 | 12 | 11 / 6 |
| 0.747 | 5 | 3 | 2 / 1 |
| 0.816 | 1 | 2 | 1 / 1 |
| 0.858 | 0 | 2 | 0 / 1 |
| **0.9766** | **0** | **1** | **0 / 0** |

**Recorded: 0.9765511603978303**, under `baseline:classical-f3-v1@12efdd3e5ebf`. It approves one gold validation case, correctly. It is the same value the earlier margin gave. The labels approve 13 gold and 12 silver.

## The check through the runner (validation, not a selection input)

Track C's runner, from clean commit `4f0efac`. Every number is the same as before Track C's precisions. The runs are logged in a separate PR.

| | Coverage | False approvals | Decision accuracy | Evidence recall | Span validity | Red-flag false holds |
|---|---|---|---|---|---|---|
| Gold validation | 1/40 | 0/1 | 16/40 | 51/507 | 340/340 | 6/7 |
| Silver validation | 0/40 | 0/0 | 12/40 | 40/427 | 348/348 | 5/5 |

- **Outcomes:** gold gets 1 approval, 38 escalations and 1 records request; silver gets 40 escalations. Every gold- or silver-derived `ESCALATE` is right (14/14, 12/12), and almost every records request and approval is missed.
- **This is a weak row.** That's a fair result for a baseline, but it's worth saying plainly. Its safety comes from escalating nearly everything.

## Convergence (`python -m policylens.classical.convergence f3`)

@@The rule,@@ fixed before any row was measured: the final gradient norm is at most 1e-3 of the norm at zero weights, and the objective moves by less than 1e-6 of itself over the last 100 steps. Each refit equals the frozen weights.

@@The chosen fits (C10, balanced, k = 5, seed 20261032) have not converged.@@ Every leaf's objective still moves by 6e-5 to 2e-2 of itself per 100 steps; C15's gradient is also just outside the rule.

| Leaf | Final gradient norm (× start) | Objective change, last 100 steps | Objective |
|---|---|---|---|
| C2 | 7.2e-04 (7.0e-04) | 3.5e-05 | 0.1090 |
| C4 | 8.2e-04 (6.6e-04) | 1.0e-05 | 0.1575 |
| C5 | 6.0e-04 (4.8e-04) | 1.1e-05 | 0.1228 |
| C6 | 5.7e-04 (3.9e-04) | 2.5e-05 | 0.0992 |
| C8 | 8.9e-05 (9.0e-06) | 5.3e-06 | 0.0003 |
| C9 | 5.0e-04 (1.1e-04) | 4.1e-05 | 0.0608 |
| C10 | 5.7e-04 (1.1e-04) | 1.5e-04 | 0.0807 |
| C12 | 6.1e-04 (9.2e-04) | 1.1e-04 | 0.1412 |
| C15 | 8.6e-04 (1.1e-03) | 2.9e-04 | 0.1258 |

- @@At C = 0.1 and 1@@ (the other grid points at the chosen class weight and k), only C6 at C = 0.1 and C12 at C = 1 meet the rule. Every fit is in `f3_convergence.v1.json`.
- @@It changes predictions.@@ Refit with 8,000 and 32,000 steps, the fits meet the rule (except C8, nearly separable, whose probabilities move by under 0.004). On validation's 80 cases, they change the likeliest status on C2 (6 cases), C15 (5), C4 (3), C5 (3) and C6 (2), and which red flags are uncertain at the margin (C4 4, C5 3, C6 2).
- @@So the frozen model is a 2,000-step fit,@@ early-stopped short of the L2 optimum. It is deterministic and reported as it is. Refitting to convergence would change the weights, the margin, the threshold and every number above.

## The row freeze

- **Files:**
  - `policylens/classical/f3.py`, `tfidf.py`, `negex.py`, `durations.py`, `logreg.py`;
  - `policylens/classical/models/f3_classical.v1.json`: the chosen settings, the weights, each leaf's vocabulary, the margin and the red-flag leaves.

  The trials record isn't a row file. The BM25 setup (`retrieval/`) is shared plumbing, as for B1 and PolicyLens. The operating point sits in `decide/thresholds.py`, keyed by the weights' hash, so any change to the model file leaves the row with no threshold, and so with no approvals.
- **Leak check** (`labels/exposure.py`, Nov 17): no exposed-only phrase in any of the six files. A person from another track judges it at the freeze PR.
- **Selecting this row** instead of PolicyLens would need a signed amendment (card F3, field 10).
