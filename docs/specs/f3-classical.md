# Card F3's classical row: a logistic regression per criterion (F3/classical, Track B)

**Status (Nov 17):** trials, margin and operating point done on validation, with the fits run to convergence; ready to freeze.
- **Basis:** Track C's revised hook (main `6d0b736`) and its precisions on the margin rule (Nov 17). Dev-test isn't read (D-042).
- **Files:**
  - the code is `policylens/classical/f3.py`, and the chosen model is `policylens/classical/models/f3_classical.v1.json`;
  - beside them, `f3_trials.v1.json` records every run, the selection and the margin curve, and `f3_convergence.v1.json` records the fits' convergence.
- **The operating point** is recorded in `policylens/operating_points/F3-classical.json` (frozen with this row; #57), with its curve in `evals/results/2026-11-17-c10.2-risk-coverage-classical-f3-v1-converged/`.
- **Dates:**
  - the selection rule was committed before any run on real data (`6a5e5ae`);
  - the margin's rule was rewritten for the revised hook before its run (`a4fa796`), then corrected to Track C's precisions before its re-run (`e045626`);
  - the step count was raised to 32,000 (`8f6893c`) before the final run. Both rules were unchanged.

## What it is

- **Card F3, field 3.** For each automatable leaf, an L2 multinomial logistic regression (`classical/logreg.py`, numpy only) gives `MET`, `NOT_MET` or `NOT_DOCUMENTED`. Track C's hook runs it (`baselines/classical.py`; `docs/specs/eval.md`, "Other rows' models"):

  ```bash
  uv run python scripts/run_eval.py classical --tree data/criteria/criteria_tree.v1.json \
      --cases data/cases/dev/validation.jsonl --pool gold --gold data/gold/dev.jsonl --unblinded ishan \
      --red-flags-file data/criteria/red_flags.v1.json --classical policylens.classical.f3:model \
      --classical-arg policylens/classical/models/f3_classical.v1.json --name classical-f3-validation-gold
  ```

  The hook names it `classical-f3-v1@957883dd7ad1`, from the model file's SHA-256, and its verdicts are `baseline:classical-f3-v1@957883dd7ad1` (D-025).
- **What it reads:** the leaf's top-k passages by BM25, with the leaf's retrieval query. This is the configuration B1 and PolicyLens share (`chunk_document`, `BM25Index`, `query_for`). Those are chunks of up to `MAX_CHARS`, not single sentences, so "the top-k sentences" (card F3) are the shared chunks here.
- **Features:**
  - TF-IDF word n-grams (1–2, at most 2,000) of the k passages together, with the vocabulary from that leaf's training passages only;
  - negation cue counts (`negex`);
  - durations against the leaf's requirement (`durations`);
  - flags from the structured record: log(1 + count) of each rendered resource kind, procedures that name therapy, and whether there's an imaging order.
- **The fit:** 32,000 steps of `logreg.fit` (`f3.ITERATIONS`), so every fit converges (see "Convergence"). `logreg.py` is unchanged, and its default stays 2,000 for F1 and F2.
- **What the hook gets back** (`read`):
  - **evidence:** the passage that, scored alone, pushes hardest towards the predicted status;
  - **`MET` or `NOT_MET`:** an accepted reading (SUPPORTS or REFUTES), scored with that status's probability. `NOT_DOCUMENTED` is no reading;
  - **on a red-flag leaf only** (card F3, "Uncertainty"), when the gap between its two likeliest statuses' probabilities is at most the margin: one reading the model doesn't accept, whatever its likeliest status, `NOT_DOCUMENTED` included, with the stance of its likeliest documented status.
    - The hook makes that leaf `NEEDS_JUDGMENT` (D-054), so an uncertain red flag goes to a nurse, never to a records request (D-021).
    - Only a leaf for which BM25 finds no passage has no prediction, and so no gap and no reading;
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
| C0.1-none-k5 | 0.4956 | 0.5143 | 0.5054 | 0.5051 | 11 |
| C0.1-bal-k3 | 0.4688 | 0.5591 | 0.5093 | 0.5124 | 10 |
| C0.1-bal-k5 | 0.5048 | 0.5591 | 0.5310 | 0.5316 | 9 |
| C1-none-k3 | 0.5584 | 0.6098 | 0.5287 | 0.5656 | 5 |
| C1-none-k5 | 0.5192 | 0.5483 | 0.5321 | 0.5332 | 8 |
| C1-bal-k3 | 0.5252 | 0.6340 | 0.5631 | 0.5741 | 4 |
| C1-bal-k5 | 0.5465 | 0.6202 | 0.5280 | 0.5649 | 6 |
| C10-none-k3 | 0.5904 | 0.6082 | 0.5626 | 0.5871 | 3 |
| C10-none-k5 | 0.5171 | 0.5943 | 0.5478 | 0.5531 | 7 |
| **C10-bal-k3** | **0.5801** | 0.6331 | 0.5755 | **0.5962** | **1** |
| C10-bal-k5 | 0.5648 | 0.6546 | 0.5452 | 0.5882 | 2 |

**Chosen: C = 10, balanced class weight, k = 3, seed 20261030** (the median of the point's three seeds).
- **What convergence changed.** At 2,000 steps the choice was C10-bal-k5 (0.6008, beating C10-bal-k3's 0.6004). Converged, C10-bal-k5 fell to 0.5882 and C10-bal-k3 to 0.5962, so C10-bal-k3 now leads by 0.008.
- The best point still sits at the grid's edge (the largest C), and the card fixes the grid.
- The chosen run's macro-F1 per leaf:

| C2 | C4 | C5 | C6 | C8 | C9 | C10 | C12 | C15 |
|---|---|---|---|---|---|---|---|---|
| 0.556 | 0.376 | 0.654 | 0.614 | 1.000 | 0.510 | 0.562 | 0.365 | 0.585 |

- **Cost:** the trials and the margin curve took 22.4 CPU-minutes, and the convergence report 3.6, against the card's budget of 1 CPU-hour.

## The margin, fixed before its run

**The rule** (`a4fa796`, with Track C's four precisions of Nov 17 in `e045626`):
1. **What it guards:** on red-flag leaves only, the smallest margin m at which no validation case whose labels mark a red-flag leaf `MET` or `NEEDS_JUDGMENT` is sent to `INSUFFICIENT_DOCUMENTATION`.
   - That is D-021, and card F3's "a present red flag sent to INSUFFICIENT_DOCUMENTATION, which the gate holds at zero".
   - A doubtful red flag counts too, since D-021 sends it to a nurse.
2. **Each pool on its own labels, checked separately:** silver validation on silver labels, gold validation on settled gold (`data/gold/dev.jsonl`).
3. **Uncertain at a gap at most m.** The candidates are 0, every top-two gap the model gives on validation's red-flag leaves, and 1.
   - So the margin is a gap the model gave, as D-055's thresholds are confidences the system gave.
   - **A deviation from card F3,** which says "less than".
4. **Uncertainty overrides the predicted status,** `NOT_DOCUMENTED` included (see "What the hook gets back").
5. **The margin first, then the threshold.** The margin changes the would-be approvals, and rule 5's threshold is then drawn on them by D-055's rule. Rule 5 only stops approvals, so it can't change a misroute.

**Why a margin always exists:** raising it only turns red-flag readings into ones the model doesn't accept, and a red flag in doubt escalates. At 1, every red flag is in doubt.

**The curve** (153 points, all in `f3_trials.v1.json`; would-be approvals are before rule 5):

| Margin | Red-flag misroutes: silver / gold | Would approve: silver / gold | False among them: silver / gold |
|---|---|---|---|
| 0 | 4 / 2 | 13 / 15 | 6 / 7 |
| 0.039 | 3 / 2 | 13 / 15 | 6 / 7 |
| 0.058 | 2 / 2 | 13 / 15 | 6 / 7 |
| 0.095 | 2 / 1 | 13 / 14 | 6 / 6 |
| 0.488 | 1 / 1 | 11 / 12 | 6 / 5 |
| 0.696 | 1 / 0 | 11 / 10 | 6 / 5 |
| **0.7544** | **0 / 0** | **10 / 10** | **5 / 5** |

**Chosen margin: 0.754385393192528,** the gap of the silver red flag that keeps a misroute until then. It is high, so many red-flag leaves are in doubt and their cases escalate instead of getting a records request.

## The operating point (D-055's rule)

`scripts/risk_coverage.py --classical policylens.classical.f3:model --classical-arg <the model file>`, from clean commit `8c3e9c3`, after the margin. The rule is the lowest threshold at which neither validation pool has a false approval.

| Threshold | Approved: silver | Approved: gold | False: silver / gold |
|---|---|---|---|
| 0.467 (lowest) | 10 | 10 | 5 / 5 |
| 0.690 | 3 | 7 | 2 / 3 |
| 0.804 | 2 | 4 | 1 / 0 |
| 0.818 | 2 | 3 | 1 / 0 |
| **0.8476** | **1** | **3** | **0 / 0** |

**Recorded: 0.8476276170452934**, under `baseline:classical-f3-v1@957883dd7ad1`, in `policylens/operating_points/F3-classical.json`. It approves one silver and three gold validation cases, all correctly. The labels approve 12 silver and 13 gold.

## The check through the runner (validation, not a selection input)

Track C's runner, from clean commit `082bd8e`. The runs are logged in a separate PR.

| | Coverage | False approvals | Decision accuracy | Evidence recall | Span validity | Red-flag false holds |
|---|---|---|---|---|---|---|
| Gold validation | 3/40 | 0/3 | 18/40 | 66/507 | 325/325 | 6/7 |
| Silver validation | 1/40 | 0/1 | 13/40 | 48/427 | 336/336 | 5/5 |

- **Outcomes:** gold gets 3 approvals, 36 escalations and 1 records request; silver gets 1 approval, 38 escalations and 1 records request.
  - Every label-derived `ESCALATE` is right (14/14 gold, 12/12 silver).
  - Approvals are right on 3/13 gold and 1/12 silver cases, and records requests on 1/13 gold and 0/16 silver.
- **Against the 2,000-step fit:** coverage rose from 1/40 to 3/40 on gold and from 0/40 to 1/40 on silver, still with no false approval. Evidence recall rose from 51/507 to 66/507 on gold.
- **This is a weak row.** That's a fair result for a baseline, but it's worth saying plainly. Its safety comes from escalating nearly everything.

## Convergence (`python -m policylens.classical.convergence f3`)

**The rule,** fixed before any row was measured: the final gradient norm is at most 1e-3 of the norm at zero weights, and the objective moves by less than 1e-6 of itself over the last 100 steps. Each refit, at the row's 32,000 steps, equals the frozen weights.

The chosen fits (C10, balanced, k = 3, seed 20261030):

| Leaf | Final gradient norm (× start) | Objective change, last 100 steps | Objective | Converged |
|---|---|---|---|---|
| C2 | 3.2e-06 (2.4e-06) | 2.9e-08 | 0.0841 | yes |
| C4 | 2.5e-06 (1.0e-06) | −9.1e-10 | 0.1356 | yes |
| C5 | 3.7e-06 (2.9e-06) | 5.5e-09 | 0.1212 | yes |
| C6 | 2.9e-06 (2.4e-06) | −5.4e-10 | 0.1183 | yes |
| C8 | 1.2e-07 (1.5e-08) | 3.1e-10 | 7.5e-08 | see below |
| C9 | 1.5e-06 (3.9e-07) | 1.8e-10 | 0.0933 | yes |
| C10 | 6.1e-06 (1.3e-06) | −6.4e-09 | 0.0569 | yes |
| C12 | 5.1e-06 (5.7e-06) | −1.5e-09 | 0.1775 | yes |
| C15 | 2.9e-06 (2.9e-06) | 3.9e-09 | 0.1131 | yes |

- **C8 can't meet the objective test at any step count.** Its 120 training labels (this seed's resample) are all `MET`, a single status. The intercepts aren't penalized, so the objective has no finite minimum: it creeps towards 0 (7.5e-8 now) by 3e-10 per 100 steps.
  - Its gradient is 1.5e-8 of its start, far inside the rule.
  - Its prediction is `MET` whatever the steps.
- **C = 0.1 and 1** (at the chosen class weight and k) converge on every leaf but C8, for the same reason. Every fit is in `f3_convergence.v1.json`.
- **Why 32,000 steps:** at `logreg`'s default of 2,000, no chosen leaf met the rule, and refitting to convergence changed validation predictions. So the 2,000-step model was an early-stopped fit, not the card's L2 optimum.

## Known limits

- F3's operating point is one validation case's own confidence, and numpy's floating-point sums can differ by about 3e-16 between machines, so a case exactly at the threshold could flip between approve and escalate on another machine; on Track C's machine no outcome changed (Nov 18).

## The row freeze

- **Files:**
  - `policylens/classical/f3.py`, `tfidf.py`, `negex.py`, `durations.py`, `logreg.py`;
  - `policylens/classical/models/f3_classical.v1.json`: the chosen settings, the step count, the weights, each leaf's vocabulary, the margin and the red-flag leaves;
  - `policylens/operating_points/F3-classical.json`: the operating point, under the weights' hash (#57). `decide/thresholds.py`, frozen with F3/policylens, holds only PolicyLens's own points and isn't touched. Any change to the model file changes its hash, which leaves the row with no threshold, and so with no approvals, until a new point is recorded.

  The trials and convergence records aren't row files.
- **What isn't frozen here:** the BM25 setup (`retrieval/`), which is shared plumbing, as for B1 and PolicyLens.
- **Leak check** (`labels/exposure.py`, Nov 18, with the operating-point file): no exposed-only phrase in any of the seven files. A person from another track judges it at the freeze PR.
- **Selecting this row** instead of PolicyLens would need a signed amendment (card F3, field 10).
