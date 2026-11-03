# Datasheet: PolicyLens synthetic lumbar MRI cases

**Stub.** The full datasheet is written at B12.1. Until then, this file collects the disclosures it must make, as they happen, so none is lost.

## Disclosures

Each one is stated in the B12.1 datasheet and in the Read #1 pre-registration.

| Date | What | Who it affects | Record |
|---|---|---|---|
| 2026-10-29 to 10-30 | Holdout red-flag membership was visible through PR #1 (the assignment's `branch` field) | All three team members; no system read it | D-028 |
| 2026-10-31 | Track C's session read the validation concept manifests (planned statuses and planted spans) while tuning B0 rules v0 | Track C's gold labels on validation cases, including the 30 shared ones; B0's validation numbers are tuning numbers only | D-033 |
| 2026-11-01 | The silver audit (B8.1) checks 80 silver train cases, 20% of all ~400 silver, with no holdout case. Holdout silver isn't read, because that would mean people reading holdout text outside the scheduled reads (D-008). Its error rate is estimated from train's, as it comes from the same generator and rules, except that each partition has its own templates | Holdout silver labels and any result scored on them, the false-approval target included | team decision, Nov 1; `docs/specs/silver-audit.md`; PLAN.md §9.5 |
| 2026-11-01 to 11-02 | Round 1 dealt 20 of the 40 dev-test gold cases as singles (5, 5 and 10 per labeler), so each labeler read some dev-test charts before freezing their rows, against the experiment cards' "By people" rule. No manifest, score or error was seen. The remaining dev-test gold is labeled only after the row freeze | Every row's dev-test results: each row's frozen files are leak-checked against the 20 charts before dev-test is scored, and Week 9 reports exposed and unexposed cases apart | D-042; `docs/specs/dev-test-exposure.md` |
| 2026-11-03 | The C10 rule that a clinical question only characterizing an established diagnosis is `NOT_DOCUMENTED` (D-040) is exercised on train and validation only: both such order wordings were dealt to bank A (D-034), so no dev-test or holdout order carries one | C10 results on dev-test and the holdout say nothing about that branch; the train audit's C10 rate covers it | `docs/specs/silver-labels.md`, Nov 3 update |
| 2026-11-03 | After the Nov 3 silver update, silver dev approves 46 of 200 cases (23%). The false-approval target needs at least 73 approvals with none false (37% of 200), so the silver holdout, from the same generator, cannot certify 5% even with no false approval (46 approvals bound it at 7.7%). All 15 approvals lost on dev come from C2's one-quote rule (D-040) | The false-approval claim on the silver holdout: pre-registered as a limit, not a target met; F3's coverage | D-045 |
| standing | Gold labelers know the injection template catalog exists; all three review or build from it | All gold labels | labeling guide, changelog |
| standing | The paper cases were written by the Track B owner, who also labels them; a Track A member labels 4 of them before reading the taxonomy | The labeling guide's Section 5 | labeling guide, changelog |
| 2026-10-31 | Code-written chart lines (imaging order, red-flag screen, PT summary) use a small fixed set of phrasings, so a keyword baseline tuned on validation reads them nearly as well as silver does | B0 and any reading of how hard the dev cases are. Fixed Oct 31 for the order: its lines are now dealt into a tuning bank and a scoring bank. The PT summary stays canonical | Phase 2 checkpoint G1; D-034 |
