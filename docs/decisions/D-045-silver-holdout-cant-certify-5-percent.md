# D-045: Keep the 200/200 holdout; pre-register that silver holdout can't certify 5% false approvals at about 23% approvable; C2's one-quote rule is a limitation of F3

- **Status:** Accepted (Nov 3)
- **Date:** 2026-11-03
- **Decided by:** the team, on Nov 3

## Context
- **What the target needs.** The false-approval target is a Wilson 95% upper bound of 5% or less on the cases auto-approved. With no false approval, that needs at least 73 approvals; 74 gives 4.9%. On 200 silver holdout cases that is the 37% approvable the experiment cards name (§2.1).
- **What the cohort now gives.** After the Nov 3 silver update (D-040, Track A's part-2 review), silver dev approves 46 of 200 cases, 23%. The holdout comes from the same generator and mix, so it should approve about the same share: about 46 cases. With no false approval, 46 approvals bound the rate at 7.7%.
- **Where the approvals went.** All 15 lost on dev (61 to 46) come from C2. Under D-040, care and the persisting symptoms must be in one quote or run (Q2, Q17). A rendered record line, such as a care plan or a medication course, shows the care only. So 30 of 103 C2 `MET` labels became `NOT_DOCUMENTED`, and 15 of those cases moved from approval to a records request.

## Decision
- **Keep the holdout at 200 gold-and-silver cases as generated** (D-031). It isn't regenerated or enlarged for more approvals.
- **Pre-register it** in read #1's and read #2's pre-registrations (`evals/preregistration/read-N.md`, PLAN.md §11.3). At about 23% approvable, the silver holdout can't show the false-approval rate is 5% or less, even with no false approval. The read reports the observed count, its Wilson interval, and this limit. It doesn't claim the target.
- **A limitation of card F3:** C2's one-quote rule. A system that follows rubric v1 can't approve from structured care records alone. A case whose only evidence of four weeks of care is a rendered care plan or medication course goes to a records request, even when a note elsewhere says the symptoms persist. That lowers coverage on purpose. It's the cost of verifying quote by quote (D-009), and F3's results state it beside coverage.

## Alternatives considered
- **Enlarge or regenerate the holdout for more approvals:** it would change a sealed set after its hashes were committed (D-031), and choose its mix after seeing dev's results.
- **Relax C2 to let a care line and a symptoms quote add up:** D-040 rejected it. Q2 is Decided, and the pipeline verifies each quote on its own.
- **Report only gold for the false-approval target:** gold holdout has 40 cases, and fewer approvals still.

## Consequences
- **Read #1 and #2 pre-registrations** (Track C, the evaluation steward) carry the sentence above, and the 73-approval arithmetic.
- **F3's results and the final report** list C2's one-quote rule among the limitations, with dev's count: 15 of 200 cases.
- **The datasheet** notes the approvable share on silver dev (46 of 200) beside the 37% the target needs.
- **Unchanged:** the target, the decision rules (cards §2.6), and the contract.
