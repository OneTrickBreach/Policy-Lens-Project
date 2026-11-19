# Classical rows: shared features (cards F1, F2, F3; Track B)

**Status (Nov 15):** The shared pieces are built and tested on data written for the tests (`policylens/classical/`, `tests/classical/`):
- the numpy-only logistic regression, so `uv.lock` doesn't change, and TF-IDF;
- the negation module and the durations module.

F1/classical, F2/classical and F3/classical build on them, each on its own branch (`f1-classical.md`, `f2-classical.md`, `f3-classical.md`). Each row reports its fits' convergence with `python -m policylens.classical.convergence <row>`, which refits from outside `logreg.py`.

## Logistic regression: `logreg.py` (`logreg-v1`)

- **The cards' model:** multinomial, with an L2 penalty. The objective is scikit-learn's divided by n: the mean weighted cross-entropy plus ‖W‖² / (2·C·n). The intercepts aren't penalized.
- **Deterministic:**
  - the weights start at zero;
  - 2,000 steps of Nesterov's accelerated gradient, with the step set from Böhning's bound on the Hessian;
  - σ_max is found by power iteration from a fixed start.

  The same data gives the same bytes. The fit draws no random number; a row's randomness comes only from its card's seeds, applied to the data.
- **Class weight:** "balanced" uses scikit-learn's n / (K · count); None weights every sample 1.
- **Tests checkable by hand:**
  - two points, whose optimum solves w = σ(−2w), so w ≈ 0.337;
  - with no features, the intercepts reach the class shares (3/4 and 1/4, or 1/2 each when balanced);
  - a smaller C shrinks the weights, and more steps don't lower the objective.

Both modules are rule-based: no model and no training. They read only the text they are given, and every result carries character offsets (D-016), so a feature traces back to its words.

## TF-IDF: `tfidf.py`

- **Smoothed IDF:** ln((1 + n) / (1 + df)) + 1, with rows scaled to unit length, as in scikit-learn's defaults.
- **The vocabulary:** the n-grams in at least 2 documents, the 5,000 most frequent kept, with ties broken by the n-gram itself. The same text always gives the same vocabulary.
- **Each row fits it on its own training text only.**

## Negation: `negex.py` (`negex-v1`)

After NegEx (Chapman et al., 2001), as card F2 names it.

- **Cues.** A pre-cue negates up to `WINDOW` = 5 words after it ("denies fever"). A post-cue negates up to 5 words before it ("fracture was ruled out"). The longest cue wins ("no evidence of" over "no").
- **The scope stops early** at a clause break (`;` `:` `.` `?` `!` or a line end) or at a terminator. The terminators are "but", "however", "although", "except" and the like, and also "reports", "endorses", "complains of", "presents with" and "positive for", which mark a compound negation's finding (taxonomy, `CMP-` templates).
- **A comma never ends a scope,** so a review-of-systems list stays negated. The cost is NegEx's known miss: "no numbness, worsening weakness" negates the weakness too. A test pins this.
- **Pseudo-negations negate nothing:** "no change", "not only", "without difficulty", and others. "Absent" alone isn't a cue, because "absent ankle reflexes" is a finding.
- **`features(text)`:** cue counts by direction, and the share of the text's words inside a scope.

## Durations: `durations.py` (`durations-v1`)

- **A duration is a number and a unit, in weeks:** digits or number words ("a", "a couple of", "two" …), and days, weeks, fortnights, months (52/12 weeks) or years. A range ("6-8 weeks", "two to three months") keeps its low and high ends.
- **"… ago"** says when, not how long ("started PT 2 weeks ago"). It is flagged and never counted as how long care lasted.
- **Vague durations** ("over the spring", "a few weeks", "for some time") are counted, never converted. Their length comes from the record, never from the note (taxonomy, `VAGUE_DURATION`).
- **Dates are not durations.** The onset check reads them (`verify/temporal.py`, D-043).
- **`required_weeks(claim)`:** the claim's requirement ("at least four weeks" → 4).
- **`features(text, required)`:**
  - whether a duration is stated, and the longest and shortest;
  - whether any is "ago", and whether any is vague;
  - the longest minus the requirement, and whether it meets the requirement or falls short.

  Missing values are 0, with a flag beside them.

## What no list was written from

The cue lists are NegEx's, plus the negation cues the taxonomy names for every partition. The duration and vague patterns are general English. None was written from dev-test or holdout text. Each row that uses them freezes these files with its own (`row_freeze.py`), and they go through the leak check (`labels/exposure.py`).
