# D-065: Amendment 4: the headline is escalation quality and citation accuracy (Appendix A §4)

- **Status:** Proposed (Dec 4). It is signed by all three (Contract Clause 6) when this record's pull request merges with all three approving: Track A as originator, Track B and Track C. The change request is issue #83 (`change-request`). No scoping condition changes, so it doesn't need the instructor's approval. It is in force before read 2's results are reported.
- **Date:** 2026-12-04
- **Decided by:** the team: Track A (originator), Track B, Track C

## Context
- **What the specification says.** Appendix A §4's table has the row "Coverage (headline): cases auto-approved at the dev-chosen threshold; reported, with its interval".
- **Card F3, field 11** (Oct 25, before any run): "The headline becomes escalation quality and citation accuracy, not coverage. That changes the specification's headline, so we would tell the originator in writing (Contract Clause 4), and amend the contract if it lasted to the final report (Clause 6)."
- **D-064** (Accepted Dec 4): no candidate is eligible, so auto-approval is off, and PolicyLens runs with stage 2 advisory (D-047). Read 2's pre-registration (#80) reports advisory and fixed this headline before the read.
- **It lasts to the final report** (Dec 15), so field 11 needs this amendment.

## Decision
Amendment 4. In Appendix A §4:
- in the table, replace "Coverage (headline)" with "Coverage";
- under the table, add: "The headline is escalation quality and citation accuracy: escalation precision, evidence recall, span validity and support precision, each against its target above. Coverage and the false-approval rate are still reported, each with its interval; while auto-approval is off, the false-approval target is reported as not certified, never as met."

Only the headline moves. No metric, definition or target changes.

## Alternatives considered
- **No amendment, coverage still the headline.** The headline would be 0 by construction, which field 11 rules out, and the report would contradict the signed text.
- **A new target for the headline,** such as an escalation precision line. That would add a target after dev-test, which tunes the contract to the result (D-064, "Alternatives").

## Consequences
- **The report and the showcase** lead with the four metrics, gold and silver apart, each with its Wilson interval and its target.
- **Coverage and the false-approval rate** are still reported. Under advisory they are 0 of 40 and 0 of 200 approvals, by construction, and the false-approval target is "not certified". The gated run's observed numbers go beside them, as read 2's pre-registration says.
- **Escalation precision is the headline's weakest part on dev-test** (0.487 gold, 0.361 silver, against 0.70), and the report says so (D-064).
- **The signed files in `docs/contract/` aren't edited.** The amendment is row 4 of [`docs/contract/amendments.md`](../contract/amendments.md).
- **PLAN.md's metrics table** (its "Coverage (headline)" row) changes to match, in a follow-up.
