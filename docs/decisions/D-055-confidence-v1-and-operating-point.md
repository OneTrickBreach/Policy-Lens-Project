# D-055: Confidence v1, rule 5 per verifier, and the operating point on dev (C10.2)

- **Status:** Accepted (Nov 17). Proposed by Track C (C10.2) on Nov 14.
  - **Track B approved it on Nov 15,** asking for two additions, made the same day: the silver it used (the B9.2-fixed silver), and the freeze at the row freeze (Decision 6).
  - **Track A approved it on Nov 17,** with one note: Decision 3 as worded read as 0, since no threshold has a false approval here. The rule is now stated as the code applies it.
  - The operating point is recorded before holdout read #2, as PLAN.md §11.1 asks, and frozen at the row freeze, before dev-test is scored.
- **Date:** 2026-11-14
- **Decided by:** Track C

## Context
- **What PLAN.md asks.** §5 lists structural confidence's components and rule 5: "a below-threshold confidence turns a would-be approval into `ESCALATE`". §11.1 says the operating point is "chosen on dev from the risk–coverage curve, recorded in an ADR before holdout read #2".
- **v0 had no threshold.** It took the weakest component and stopped there.
- **The curve depends on the verifier.** The confidence includes the lowest stage-2 score on the approval path. Card F2's technical-debt note: "any verifier change forces F3's threshold to be chosen again."
- **Dev is validation only.** It has 40 silver and 40 gold cases; dev-test waits for the row freeze (D-042).
- **The silver is the B9.2-fixed silver** (PR #40, merged Nov 14). Every curve below ran after it merged, and each run's `config.json` records its hash (`data/gold/silver_dev.jsonl`, SHA-256 `59730037…`).

## Decision
1. **Confidence v1** (`confidence-v1`, `decide/confidence.py`):
   - It is the weakest of the four fractional components (typed share, retrieval agreement, self-consistency, lowest support score).
   - It is 0 when a citation on the approval path failed stage 1.
   - It has no fitted weights: 80 dev cases would fit noise, and weakest-link means any component alone can lower it.
2. **Rule 5** (`decide.case_outcome`, `pipeline-v4`):
   - A would-be approval below its verifier's recorded threshold escalates.
   - Thresholds are recorded per verifier name, including the weights' hash (`decide/thresholds.py`, `OPERATING_POINTS`).
   - **A verifier with no recorded threshold approves nothing**, so no verifier can approve before its curve is drawn.
3. **The operating point rule**, fixed before any curve was drawn: **the candidate thresholds are the confidences of the would-be approvals, and the point is the lowest candidate at which no dev pool (silver or gold validation) has a false approval** (`thresholds.operating_point`).
   - Raising the threshold only removes approvals, so every higher candidate also has none.
   - The point is always a real would-be approval's confidence, never a value between them. Below the lowest candidate every threshold approves the same cases, so "the lowest threshold" alone would read as 0.
   - Here the one would-be approval (a silver case, correct) has confidence 0.3161, so that is the point.
4. **The curves** (`scripts/risk_coverage.py`, results `evals/results/2026-11-15-c10.2-risk-coverage-*`, at fb256e5, clean):
   - The pipeline runs in gate mode, with retrieval and extraction replayed, so no LLM calls are made.
   - A case's would-be outcome is rules 1 to 4.

   | Verifier | Silver: would approve (labels approve) | Gold: would approve (labels approve) | False approvals | Operating point |
   |---|---|---|---|---|
   | DeBERTa-v3-large NLI (pinned) | 0 (12) | 0 (13) | 0 | none: approves nothing |
   | `policylens-verifier-v1/lr3e-05-won-e5-s20261030@6d3664b6333a` (C10.3, D-056) | 1 (12) | 0 (13) | 0 | **0.3161** |

5. **The 2-of-3 sample rule (`MIN_MET_READINGS`, D-054) stays.** With it set to 1, the fine-tuned verifier would approve 2 silver cases and still no gold one, with no false approvals. That is too little gain to drop a safety rule.
6. **The operating point freezes at the row freeze (Nov 17),** with card F3's PolicyLens row: before any dev-test case is scored, not only before read #2.
   - `decide/thresholds.py` and `decide/confidence.py` join `F3/policylens`'s frozen files (`docs/specs/eval.md`), so CI fails if either changes without a recorded re-freeze.
   - No threshold is chosen or moved on dev-test or the holdout.

## Alternatives considered
- **A learned confidence** (logistic regression on the components): with 0 or 1 would-be approval per pool there is nothing to fit.
- **Pick the threshold for a target risk** (e.g., Wilson upper bound ≤ 5%): dev can't certify 5% (D-045), and no false approval is the most dev can show.
- **One threshold for every verifier:** the scores of different verifiers aren't the same probability (card F2).

## Consequences
- **While stage 2 is advisory (D-047), rule 5 changes no outcome.** The logged pipeline runs change only in confidence and provenance (`pipeline-v4`), and are re-logged.
- **Coverage is bounded by extraction, not by stage 2 or the threshold.**
  - With the fine-tuned verifier in gate mode, 25 validation cases are approvable by labels. Only 1 (silver) would approve; 23 escalate and 1 gets a records request.
  - The blocked leaves are documentation leaves (C9, C10, C12, C8), which one sample reads `MET` and the other two don't (F-010).
  - That is C11.1's and card F3's problem to measure, not a reason to move this rule.
- **0.3161 rests on one silver case.** The threshold binds on no dev case. A holdout approval below it escalates.
- **The point is chosen again** whenever the verifier, the confidence formula or the decision rules change: on validation, by the same rule. After the row freeze that is a recorded re-freeze of `F3/policylens`, never a choice made with dev-test results in view.
- **Validation's D-033 exposure.** Track C drew the curves and has read validation's concept manifests (D-033), and validation is the only dev partition the point can be chosen on. The effect is minor: the rule was fixed before any curve was drawn, and it reads the point off the curves with no judgment left to bias.
