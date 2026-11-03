# D-045: The 5% false-approval bound is reported, not certified, on the 200-case silver holdout

- **Status:** Accepted (Nov 3). Track C proposed it; Track A and Track B agreed in the group that night.
- **Date:** 2026-11-03
- **Decided by:** the team

## Context
- **The target.** The contract's specification (§4) sets a false-approval Wilson upper bound of at most 5% on the silver holdout. Its split is fixed at silver 200 dev / 200 holdout.
- **What certifying it takes.** With no false approval among *n* auto-approved cases, the upper bound is 3.84/(*n* + 3.84). So 5% needs at least 73 approvals with none false, or 110 with one: 37% of 200 (card F3).
- **What silver allows.** After Track A's part-2 review and D-040's one-quote rule for C2, 46 of the 200 silver dev cases are approvable (23%; 61, or 30.5%, before). The holdout's silver is regenerated with the same rules.
  - Even a system that approves every approvable holdout case would reach about 46 approvals: a bound of 7.7%.
  - At the old 30.5% it would have been 61 approvals and 5.9%. So 200 cases were never enough at our approvable share; the C2 fix widened the gap.

## Decision
- **Keep 200/200, and report the bound we reach** with its interval, beside the target.
- **Pre-register it.** Read #1's pre-registration (`evals/preregistration/read-1.md`) records the arithmetic now, so it's on file before any holdout read. Read #2's pre-registration (C12.1) states the claim it tests: at about 23% approvable, the silver holdout can't certify 5%.
- **Card F3 already covers the selection:** if no eligible candidate's silver dev-test coverage reaches 37%, the ladder alone selects (rule (b)), and we report that the 5% bound can't be certified.

## Alternatives considered
- **A bigger silver holdout** (about 320 cases for a perfect system, about 450 for one that approves 70% of what it could):
  - it changes the contract's 200/200, so it needs a signed amendment;
  - it means about 250 more holdout cases a week before the Nov 10 freeze, and about 1,000–1,350 extraction calls at read #2;
  - it would still need zero false approvals.
- **A holdout mix tilted toward approvable cases:** it changes the population the rate describes, so the bound would no longer describe the cases the system is meant for.

## Consequences
- **No amendment.** The contract says a result that misses its target is reported, not dropped. Acceptance (§7, criterion 8) asks for every §4 metric committed with its interval, not for meeting this one.
- **Gold** stays a point estimate with its interval, as the specification already says: 40 gold holdout cases can't certify 5% either.
- **F3's limitations** name the cost of D-040's one-quote rule for C2 (Track B): care and still-present symptoms in separate places now get a records request, and 15 silver dev approvals moved that way.
- **The final report** gives the bound reached, its interval, and the arithmetic above.
