# D-067: The final report's release, monitoring and threat records, written after the results

- **Status:** Proposed (Dec 9), by Track C (C14.1), for Tracks A and B to review.
- **Date:** 2026-12-09
- **Decided by:** Track C, with the team's review

## Context
- **The final report's handout** (Dec 9) asks for `MODEL_CARD.md`, `RELEASE_PLAN.md`, `MONITORING.md` and `THREAT_MODEL.md` at the `final-report` tag. It also asks for one README command that regenerates the report's main results table.
- **Where things stood:**
  - PLAN.md's layout names a model card (`docs/model-card.md`, C14.1) that was never written;
  - `RELEASE_PLAN.md` is the Week 11 plan;
  - the course discussed monitoring and threat models in Week 12 without a written deliverable, so neither file exists.
- **Every result is already in:** dev-test was scored after the row freeze (Nov 19), card F3's rule was applied (D-064), and holdout read 2 ran on Dec 4.

## Decision
1. **The four records sit at the repository root,** under the handout's names. The model card is `MODEL_CARD.md`, in place of PLAN.md's `docs/model-card.md`.
   - The proposal's governance plan (its Appendix C) was never in the repository. It now is, as it stands, in `docs/governance-plan.md`, with each change since the proposal marked, so the report's artifact index can point to it.
2. **Thresholds written now bind the next version, never this one.** That covers `RELEASE_PLAN.md`'s per-group promotion gate (§C) and `MONITORING.md`'s retraining triggers (§3). Each is written down after the results, so neither is used to judge the reported system. That system stays as its cards' rules, written on Oct 25, judged it.
3. **`scripts/results_table.py` is the report's one command.** It rebuilds card F2's table from the logged per-pair verdicts, and card F3's from the committed runs. It runs no model, and it exits 1 unless every number equals the logged one. `f2_compare.summarize` is split out of `main` for it, with the same code.
   - It also prints **D-042's sensitivity split**, which D-042 promised for Week 9 and D-064 for the report, and which hadn't been computed. It shows each row on the 20 exposed gold dev-test cases, on the 20 unexposed ones, and on the exposed cases its own owner read. The split is derived from the same verdicts and runs, and a test holds it to add back to each row's logged numbers.
   - The row owners come from `evals/row_freeze.json` (by track), and each track's labeling handle from `evals/labelers.json`, so the code names no person (Track B's review).

## Alternatives considered
- **A new holdout or dev-test run for the report:** dev-test was scored once per row, and the holdout twice, as pre-registered. A third look would bias both.
- **Re-running card F2's rows on the GPU for the README command:** it needs the Track C machine and the paid judge. Replaying the logged verdicts gives the same numbers on any machine in seconds, as `reproduce.py` replays recorded outputs.
- **Leaving monitoring and the threat model to prose in the report:** the handout's artifact index wants files at the tag.

## Consequences
- **No logged number changes,** and no frozen file is edited.
- **The rollback has a timed rehearsal** (Dec 9, `RELEASE_PLAN.md` §D). The Dec 4 production rollback wasn't timed, and the record says so.
- **PLAN.md's layout row** for the model card changes to match, in the same pull request.
