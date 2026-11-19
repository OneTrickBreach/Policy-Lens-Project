# Card F2's baseline: zero-shot NLI (F2/baseline, Track A)

Card F2, fields 3 and 5. The row is Track A's; Track C built its code and runs its trials on the Track C machine (the model needs the GPU). This page fixes the trials before any is run (Nov 17).

## What it is

- **The model:** `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli`, pinned in `local_models.py` (`nli_large`), off the shelf.
- **The premise:** the span with its context (`verify/support.py`, `premise_for`).
- **The hypothesis:** one of three templates (`criteria/hypotheses.py`).
- **The verdict:** `ENTAILED`, `NOT_ENTAILED` or `CONTRADICTED`, under one of two mappings. Its score is the probability of the label that makes the span `ENTAILED`.

## The 12 trials (validation only; card F2 allows 12)

3 hypothesis templates × 2 context widths × 2 verdict mappings.

| Setting | Options |
|---|---|
| **Template** | `claim`: the leaf's claim for either stance; the verdict table applies the stance (support-v1 today). `negation`: the claim for a supporting span, and the steward's negation for a refuting one, which must be entailed (card F2, field 3). `framed`: "The chart shows that " + the claim, for either stance |
| **Context width** | 0: the span's own sentences, what the pipeline sends today and what C10.3's verifier trained on. 1: one more sentence on either side, card F2's default (`F2_NEIGHBORS`) |
| **Verdict mapping** | `argmax`: the most probable label decides (support-v1). `margin`: as `argmax`, but an `ENTAILED` verdict whose target probability leads the runner-up by less than 0.2 is `NOT_ENTAILED` |

- **Negations** are in `data/criteria/hypotheses.v1.json`, one per leaf of tree v1. Each states what a refuting quote shows under rubric v1's `NOT_MET`, nothing more:
  - **C15's** leaves out the half the rubric presumes and never cites (Q15);
  - **C10's** says no decision depends on the MRI, as "findings won't change the plan" does.
- **The margin, 0.2,** is fixed now, with no data seen. It is not tuned.

## Choosing one setting

- **The score:** macro-F1 over the three verdicts on silver validation. It uses the same items and the same metric code that select F2's other rows (`deep`, `classical`), so every row is tuned alike (cards, "Equal tuning").
- **Ties** keep support-v1's setting: `claim`, width 0, `argmax`. A change must be strictly better.
- **Gold validation is the check, not an input.** The selected setting's C9.3 disagreement on settled gold validation (`scripts/validate_stage2.py`) is reported beside the pinned model's 0.438. No setting is chosen or dropped on it.
- **Deterministic.** Inference has no seed, so the spread is zero by construction (card F2, field 5).
- **Budget:** at most 1 GPU-hour for the 12 trials (card F2).
- **Never dev-test or the holdout.**

## Who does what

1. **Track A** fixes the templates, the negations, the margin and the rule above (this page).
2. **Track C** adds the template and mapping options to `verify/support.py`. The defaults stay support-v1, so no logged run changes. Track C then runs the 12 trials and logs them to `evals/results/<date>-f2-baseline-trials/`, with a results-index row, by PR.
3. **Track A** reviews the PR and freezes `F2/baseline`:
   - with `docs/specs/eval.md`'s files (`verify/support.py`, `verify/nli.py`, `verify/temporal.py`, `local_models.py`);
   - plus `criteria/hypotheses.py` and `data/criteria/hypotheses.v1.json`;
   - after the leak check (`labels/exposure.py`) on all of them.

## The result and the freeze (Nov 17)

Track C ran the 12 trials at `763f11e`, clean, in 10 GPU-seconds (`evals/results/2026-11-17-f2-baseline-trials/`, PR #49). Each row's context width is its own (D-057).

| Template | Width | Mapping | Silver-validation macro-F1 |
|---|---|---|---|
| claim | 0 | argmax | 0.3455 (support-v1) |
| **claim** | **1** | **argmax** | **0.3815 (chosen)** |
| negation | 1 | argmax | 0.3711 |
| framed | 1 | argmax | 0.3743 |

- **Width 1 helped every template.** The margin changed little, and `negation` did worst at width 0.
- **The gold check** (settled gold validation, gating leaves): disagreement 237/644 = 0.368, against the pinned model's 0.438 at width 0. False acceptance on spans people rejected rose from 23/164 = 0.140 to 33/164 = 0.201. Gold was the check, not an input, so the choice stands. Card F2's write-up reports both.
- **Frozen** as `F2/baseline`, with the files above and the trials' `selection.json`. The leak check found no exposed phrase in any of them.

## Known limits

- **Wording can't fix screens or C15's presumption** (rubric v1, "Stage 2 and what a quote settles"). A one-item screen ("No fever") refutes C5 by the rubric, but it doesn't entail C5's negation ("none of these: …"), and it doesn't contradict the claim either. The baseline will read it as `NOT_ENTAILED` under every template.
- **Context width is a baseline setting here.** Card F2 field 5 gives every candidate one sentence either side, but also lists width among the baseline's trials. This page reads it as: the baseline row runs at the width its trials choose. Track C confirms the other rows' width; C10.3's verifier trained at width 0.
- **The pipeline doesn't change.** PolicyLens's stage 2 is F3's (D-047, D-056), so this row's choice doesn't touch it.
