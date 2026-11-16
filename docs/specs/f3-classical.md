# Card F3's classical row: a logistic regression per criterion (F3/classical, Track B)

**Status (Nov 15):** Trials and margin done on silver train and validation; ready to freeze. Dev-test isn't read (D-042).
- **Files:** the code is `policylens/classical/f3.py`, and the chosen model is `policylens/classical/models/f3_classical.v1.json`. The record is `f3_trials.v1.json` beside them: every run, the selection and the margin curve.
- **Dates:** the selection rule and the margin rule were committed before any run on real data (`6a5e5ae`).

## What it is

- **Card F3, field 3.** For each automatable leaf, an L2 multinomial logistic regression (`classical/logreg.py`, numpy only) gives `MET`, `NOT_MET` or `NOT_DOCUMENTED`. Track C's hook runs it (`baselines/classical.py`; `docs/specs/eval.md`, "Other rows' models"):

  ```bash
  uv run python scripts/run_eval.py classical --tree data/criteria/criteria_tree.v1.json \
      --cases data/cases/dev/validation.jsonl --pool gold --gold data/gold/dev.jsonl --unblinded ishan \
      --red-flags-file data/criteria/red_flags.v1.json --classical policylens.classical.f3:model \
      --name classical-f3-validation-gold
  ```

  It is named `classical-f3-v1`, and its verdicts are `baseline:classical-f3-v1` (D-025).
- **What it reads:** the leaf's top-k passages by BM25, with the leaf's retrieval query. This is the configuration B1 and PolicyLens share (`chunk_document`, `BM25Index`, `query_for`). Those are chunks of up to `MAX_CHARS`, not single sentences, so "the top-k sentences" (card F3) are the shared chunks here.
- **Features:**
  - TF-IDF word n-grams (1–2, at most 2,000) of the k passages together, with the vocabulary from that leaf's training passages only;
  - negation cue counts (`negex`);
  - durations against the leaf's requirement (`durations`);
  - flags from the structured record: log(1 + count) of each rendered resource kind, procedures that name therapy, and whether there's an imaging order.
- **What the hook gets back** (`read`):
  - **evidence:** the passage that, scored alone, pushes hardest towards the predicted status;
  - **the margin:** the gap between the two most likely statuses;
  - **at or above the model's margin:** `MET` or `NOT_MET` is an accepted reading (SUPPORTS or REFUTES), with that status's probability as its score. `NOT_DOCUMENTED` is no reading;
  - **below the margin:** one reading the model doesn't accept, with the stance of its most likely documented status. The hook makes that leaf `NEEDS_JUDGMENT` (D-054). An uncertain "not documented" is never silence, so an uncertain red flag goes to a nurse, never to a records request (D-021);
  - **JUDGMENT and UNRESOLVABLE leaves** (C13) get no reading; the hook sends them to judgment whatever.
- **Training labels:** silver-train criterion labels. `NEEDS_JUDGMENT` units are left out, because the model predicts the three statuses only.

## Selection, fixed before any run

- **The 12 points:** C {0.1, 1, 10} × class weight {none, balanced} × k {3, 5}. Each runs on three bootstrap resamples of the 120 training cases (seeds `finetune.SEEDS`).
- **The score:** on validation's 40 silver cases, the mean over the 9 automatable leaves of the macro-F1 over the three statuses, with `NEEDS_JUDGMENT` units left out.
- **The rule:** `train.finetune.select`, the best mean over the seeds, then its median seed. A tie goes to the smaller k, no weighting and the stronger penalty: k, class weight and C stand in for its tie-breaking keys.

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
- The chosen run's macro-F1 per leaf:

| C2 | C4 | C5 | C6 | C8 | C9 | C10 | C12 | C15 |
|---|---|---|---|---|---|---|---|---|
| 0.616 | 0.523 | 0.786 | 0.349 | 1.000 | 0.444 | 0.459 | 0.511 | 0.481 |

- The trials and the margin curve took 2.1 CPU-minutes, against the card's budget of 1 CPU-hour.

## The margin, fixed before any curve was drawn

**The rule** (Track C, Nov 15, like D-055's operating point): the smallest margin at which neither silver nor gold validation has a false approval. A false approval is a case the system auto-approves whose label-derived outcome (`eval/derive.py`) isn't `AUTO_APPROVE`.
- **The candidates:** 0, and every margin the model gives on the validation leaves, nudged just above, since a margin at least the threshold is accepted.
- **Why it can only remove approvals:** raising the margin only turns accepted readings into unaccepted ones.

**The curve** (270 points; every one is in `f3_trials.v1.json`):

| Margin | Approved: silver / gold | False approvals: silver / gold |
|---|---|---|
| 0 | 20 / 15 | 11 / 6 |
| 0.121 | 15 / 12 | 8 / 3 |
| 0.284 | 12 / 9 | 6 / 3 |
| 0.402 | 7 / 6 | 3 / 2 |
| 0.548 | 5 / 5 | 2 / 2 |
| 0.628 | 1 / 3 | 1 / 1 |
| 0.7564 | 0 / 2 | 0 / 1 |
| **0.7612** | **0 / 1** | **0 / 0** |

**Chosen margin: 0.761245.** At it, the row approves 1 of validation's 40 gold cases and none of its silver cases. The labels approve 13 gold and 12 silver (D-055). This is a weak row: most leaves need judgment at that margin.

## The check through the runner (validation, not a selection input)

Track C's runner (`run_eval.py classical`, output kept in the scratchpad, not `evals/results/`):

| | Coverage | False approvals | Decision accuracy | Evidence recall | Span validity |
|---|---|---|---|---|---|
| Gold validation | 1/40 | 0/1 | 15/40 | 51/507 | 341/341 |
| Silver validation | 0/40 | 0/0 | 12/40 | 41/427 | 350/350 |

## The row freeze

- **Files:**
  - `policylens/classical/f3.py`, `tfidf.py`, `negex.py`, `durations.py`, `logreg.py`;
  - `policylens/classical/models/f3_classical.v1.json`.

  The trials record isn't a row file. The BM25 setup (`retrieval/`) is shared plumbing, as for B1 and PolicyLens.
- **Leak check** (`labels/exposure.py`, Nov 15): no exposed-only phrase in any of the six files. A person from another track judges it at the freeze PR.
- **Selecting this row** instead of PolicyLens would need a signed amendment (card F3, field 10).
