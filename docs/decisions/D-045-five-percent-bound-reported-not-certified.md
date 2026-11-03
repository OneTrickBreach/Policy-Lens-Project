# D-045: The 5% false-approval bound is reported, not certified, on the 200-case silver holdout

- **Status:** Accepted (Nov 3). Track C proposed it; Track A and Track B agreed in the group that night.
- **Date:** 2026-11-03
- **Decided by:** the team
- **One record.** Track B wrote the same decision that night (on `track-b`, as "Keep the 200/200 holdout; pre-register that silver holdout can't certify 5%"). Its points are folded in here, so this is the only D-045.

## Context
- **The target.** The contract's specification (§4) sets a false-approval Wilson upper bound of at most 5% on the silver holdout. Its split is fixed at silver 200 dev / 200 holdout.
- **What certifying it takes.** With no false approval among *n* auto-approved cases, the upper bound is 3.84/(*n* + 3.84). So 5% needs at least 73 approvals with none false (74 gives 4.9%), or 110 with one: 37% of 200, the approvable share card F3 names.
- **What silver allows.** After Track A's part-2 review and D-040's one-quote rule for C2, 46 of the 200 silver dev cases are approvable (23%; 61, or 30.5%, before). The holdout comes from the same generator and mix, and its silver labels follow the same rules (Track B re-hashed them after the Nov 3 update), so it should approve about the same share.
  - Even a system that approves every approvable holdout case would reach about 46 approvals: a bound of 7.7%.
  - At the old 30.5% it would have been 61 approvals and 5.9%. So 200 cases were never enough at our approvable share; the C2 fix widened the gap.
- **Where the approvals went (Track B's count).** All 15 approvals lost on silver dev (61 to 46) come from C2. Under D-040, care and the persisting symptoms must be in one quote or run (Q2, Q17). A rendered record line, such as a care plan or a medication course, shows the care only. So 30 of 103 C2 `MET` labels became `NOT_DOCUMENTED`, and 15 of those cases moved from approval to a records request.

## Decision
- **Keep the holdout at 200 gold-and-silver cases as generated** (D-031). It isn't regenerated or enlarged for more approvals.
- **Report the bound we reach** with its interval, beside the target. The read reports the observed count of false approvals, its Wilson interval, and this limit. It doesn't claim the target.
- **Pre-register it.** Read #1's pre-registration (`evals/preregistration/read-1.md`) records the arithmetic now, so it's on file before any holdout read. Read #2's pre-registration (C12.1) states the claim it tests: at about 23% approvable, the silver holdout can't show the false-approval rate is 5% or less, even with no false approval.
- **Card F3 already covers the selection:** if no eligible candidate's silver dev-test coverage reaches 37%, the ladder alone selects (rule (b)), and we report that the 5% bound can't be certified.
- **A limitation of card F3: C2's one-quote rule.** A system that follows rubric v1 can't approve from structured care records alone. A case whose only evidence of four weeks of care is a rendered care plan or medication course goes to a records request, even when a note elsewhere says the symptoms persist. That lowers coverage on purpose. It's the cost of verifying quote by quote (D-009).

## Alternatives considered
- **A bigger silver holdout** (about 320 cases for a perfect system, about 450 for one that approves 70% of what it could):
  - it changes the contract's 200/200, so it needs a signed amendment;
  - it would change a sealed set after its hashes were committed (D-031), and choose its mix after seeing dev's results;
  - it means about 250 more holdout cases a week before the Nov 10 freeze, and about 1,000–1,350 extraction calls at read #2;
  - it would still need zero false approvals.
- **A holdout mix tilted toward approvable cases:** it changes the population the rate describes, so the bound would no longer describe the cases the system is meant for.
- **Relax C2 so a care line and a symptoms quote add up:** D-040 rejected it. Q2 is Decided, and the pipeline verifies each quote on its own.
- **Report only gold for the false-approval target:** gold holdout has 40 cases, and fewer approvals still.

## Consequences
- **No amendment.** The contract says a result that misses its target is reported, not dropped. Acceptance (§7, criterion 8) asks for every §4 metric committed with its interval, not for meeting this one.
- **Gold** stays a point estimate with its interval, as the specification already says: 40 gold holdout cases can't certify 5% either.
- **F3's results and the final report** list C2's one-quote rule among the limitations, beside coverage, with dev's count: 15 of 200 cases.
- **The datasheet** (Track B) notes the approvable share on silver dev (46 of 200) beside the 37% the target needs.
- **The final report** gives the bound reached, its interval, and the arithmetic above.
- **Unchanged:** the target, the decision rules (cards §2.6), and the contract.
