# Card F1's classical row: a logistic regression that types policy sentences (F1/classical, Track B)

**Status (Nov 18):** 12 trials done on the validation groups, re-run under Track A's group rule (Nov 18); ready to freeze. The full draft and the test groups' score come once, after the freeze (`--full`).
- **Files:** the code is `policylens/classical/f1.py`, and the chosen model is `policylens/classical/models/f1_classical.v1.json`. The trials record is `f1_trials.v1.json` beside it, and the convergence report is `f1_convergence.v1.json`.
- **Dates:** the label rule, the groups and the trial procedure were committed before any trial (`78a6dc6`). A fix to the class names followed (`de85330`). The first run had stopped before any fit, and the rule didn't change. Track A's group rule replaced the line-offset map before the re-run (`3df4e74`).

## What it is

- **Card F1, field 3.** An L2 multinomial logistic regression (`classical/logreg.py`, numpy only) labels each policy sentence `not_a_criterion` or one of the four types. A sentence it labels as a type becomes a leaf. The claims and structure come from the baseline (`criteria/rules_draft.py`): its claim template, and its OR groups for leaves that match a baseline leaf.
- **The sentences** are F1/rules' parse of the pinned LCD (policy text `policy:L34220-v40:f1e697369cd1`), with its line and sentence split. So all three F1 rows read the same parsed text and offsets (card F1, field 5).
- **Features:**
  - TF-IDF word n-grams of the sentence, with the vocabulary from the training sentences only (55 terms for the chosen model);
  - judgment words: card F1's "reasonable", "considered" and "will affect", plus words from the criterion taxonomy's definitions;
  - modal words and time words, which are general English;
  - durations (`classical/durations.py`);
  - list position: a list item, a lead-in, a heading, the sentence's place in its line, and its length;
  - the section.
- **Deterministic:** no seeds, so the spread across seeds is zero by construction (card F1, field 5).

## Deviations from card F1 (Track A's conditions, Nov 17)

1. **The sentence labels are derived from frozen tree v1**, not labeled by the steward and then by a second member independently. So no κ is reported for sentence labels.
2. **The derivation rule**, fixed before any trial (`78a6dc6`): a sentence takes the type of the tree v1 leaf it overlaps by card F1's measure, shared characters at least 50% of the two spans' union. Any other sentence is `not_a_criterion`.
3. **Only validation groups 3–5 train or tune.** The labels of test groups 1–2 are used once, to score the full draft after the freeze.

## Groups (card F1, field 4)

- **Test, groups 1–2:** the Coverage Indications section (red flags, conservative management), as for F1/rules and F1/llm_draft. C15's degenerative-disease clause sits in that section, so it stays in test too.
- **Validation, groups 3–5:** the Associated Information section, 17 sentences, by **Track A's rule (Nov 18)** (`f1.GROUP_RULE`, `f1.assign_groups`), so every sentence has a group:
  - **group 3,** the MRI's clinical rationale: from "Lumbar MRI abnormalities alone…" through the contractor's request for the referring physician's records;
  - **group 4,** the Utilization Guidelines, from their heading to the section's end, the multiple-scans payment line included;
  - **group 5,** every other sentence: the rest of the documentation requirements (the record available and legible, the ICD-10 codes, the signed order, IDTF enrollment).

  An opening or closing sentence the rule names that isn't found exactly once raises, and so do groups that overlap. The rule gives the same partition as the line-offset map it replaced, so the re-run's trials are byte-identical (below).

  | Group | Topic (card F1) | Sentences | Tree v1 leaves |
  |---|---|---|---|
  | 3 | the MRI's clinical rationale | 5 | C9, C10 |
  | 4 | the Utilization Guidelines (repeat imaging, multiple scans) | 4 | C12, C13 |
  | 5 | the rest of the documentation requirements | 8 | C8 |

- **The derived labels:** 12 `not_a_criterion`, 4 `objective`, 1 `judgment`, and **no `temporal` or `unresolvable`**. The model can't learn a type it has never seen, so it can't type the test groups' TEMPORAL leaf (C2). This is the limit card F1 names: "it has only the policy's own sentences to learn from".

## The 12 trials (card F1, field 5: C × class weight × n-grams)

- **Scored by grouped cross-validation over groups 3–5:** each group is predicted by a model fitted on the other two.
- **Scoring:** the pooled out-of-fold labels make a draft of the validation text, scored as F1/rules' trials are (`rules_draft.evaluate` against tree v1's five validation leaves).
- **The order, fixed first:** the fewest dangerous typing errors; then the most leaves matched by clause and type; then the fewest spurious leaves; then the highest sentence macro-F1; then the simpler point (unigrams, no weighting, the smaller C).

| Point | Dangerous | Clause and type | Spurious | Sentence macro-F1 | Rank |
|---|---|---|---|---|---|
| **C0.1-bal-ng1** | **0** | **1/5** | **6** | **0.2652** | **1** |
| C0.1-bal-ng2 | 0 | 1/5 | 6 | 0.2559 | 2 |
| C0.1-none-ng1 | 0 | 0/5 | 0 | 0.2759 | 3 |
| C0.1-none-ng2 | 0 | 0/5 | 0 | 0.2759 | 4 |
| C1-none-ng1 | 0 | 0/5 | 1 | 0.2619 | 5 |
| C1-none-ng2 | 0 | 0/5 | 1 | 0.2619 | 6 |
| C10-none-ng1 | 0 | 0/5 | 5 | 0.1944 | 7 |
| C10-bal-ng1 | 0 | 0/5 | 5 | 0.1944 | 8 |
| C10-none-ng2 | 0 | 0/5 | 5 | 0.1944 | 9 |
| C10-bal-ng2 | 0 | 0/5 | 5 | 0.1944 | 10 |
| C1-bal-ng1 | 0 | 0/5 | 6 | 0.1739 | 11 |
| C1-bal-ng2 | 0 | 0/5 | 6 | 0.1739 | 12 |

Re-run on Nov 18 under Track A's group rule (`3df4e74`): every point and the ranking are byte-identical (`f1_trials.v1.json` is unchanged). Only the model file changes, as it now records the rule and each group's sentence starts in place of line offsets.

**Chosen: C = 0.1, balanced class weight, unigrams.** Fitted on all 17 validation sentences.
- **What it got:** out of fold, the chosen point matches C8 (`objective`, overlap 0.595) and misses C9, C10, C12 and C13.
- **No dangerous typing error at any point.** But no point types C13 `judgment`: when group 4 is held out, no `judgment` sentence is left to train on.
- **Cost:** under a CPU-second for all 12, against the card's 0.5 CPU-hours.
- **This is a weak row.** That's a fair result for a classical model with 17 sentences to learn from, but it's worth saying plainly.

## Convergence (`python -m policylens.classical.convergence f1`)

**The rule,** fixed before any row was measured: the final gradient norm is at most 1e-3 of the norm at zero weights, and the objective moves by less than 1e-6 of itself over the last 100 steps.

The chosen class weight and n-grams at each C:

| Fit | Final gradient norm (× start) | Objective change, last 100 steps | Objective | Converged |
|---|---|---|---|---|
| **C0.1-bal-ng1 (chosen)** | 8.4e-06 (5.8e-06) | 1.0e-06 | 0.9114 | no, by the objective: 1.1e-6 of itself |
| C1-bal-ng1 | 1.5e-05 (1.0e-05) | 8.2e-07 | 0.5546 | no, by the objective |
| C10-bal-ng1 | 4.9e-05 (3.3e-05) | −5.6e-07 | 0.2168 | no, by the objective |

- **The gradient is far inside the rule.** What's left is the accelerated method's ripple; the negative change means the objective rose slightly.
- **Unchanged by the group rule:** the weights are the same, so is every number here (`f1_convergence.v1.json` is byte-identical after the re-run).
- **Run longer, nothing changes.** Refit with 8,000 and 32,000 steps, the chosen point meets the rule (1.6e-8 and 2.4e-10 of the objective). It labels all 97 policy sentences exactly as the 2,000-step fit does.

## Known limits

- **Sentence accuracy on the test groups undercounts (Track A's review on #56, Nov 19; written before `--full` runs, so before any test score exists).** On the test section, the label rule types only C4's and C15's sentences:
  - C2 is a clause inside a longer sentence, with a best overlap of 0.28;
  - C5 and C6 each span several list items (8 and 7), with best overlaps of 0.26 and 0.28.

  So none of their sentences reaches the 50% overlap and gets a type. Sentence accuracy on test would count a correct typing of those sentences as wrong. The faithful-leaf rate and dangerous typing aren't affected, because they score drafted leaves against tree v1's leaves directly.

## The row freeze

- **Files:**
  - `policylens/classical/f1.py`, `tfidf.py`, `durations.py`, `logreg.py`;
  - `policylens/criteria/rules_draft.py` and `policylens/criteria/rules/f1_rules.json`: the parse, the claims and the structure, already frozen under F1/rules;
  - `policylens/classical/models/f1_classical.v1.json`: the chosen settings, the weights, the vocabulary, the groups and the cue lists.

  The trials and convergence records aren't row files.
- **Leak check** (`labels/exposure.py`, Nov 18, after the re-run): no exposed-only phrase in any of the seven files. A person from another track judges it at the freeze PR.
- **After the freeze, once:** `python -m policylens.classical.f1 --full` drafts the whole policy and scores the test groups (faithful-leaf rate, automatic part; dangerous typing; spurious leaves; sentence accuracy). The judges then score claim scope with the other rows' drafts (card F1, field 5).
- **Selecting this row** would replace the LLM drafting that specification §2 describes, so it would need a signed amendment (card F1, field 10).
