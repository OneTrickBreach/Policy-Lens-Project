# D-050: Amendment 2: after the row freeze, a criterion below κ 0.70 is reported, not rewritten

- **Status:** Proposed. The instructor approved it in writing, by email, on Nov 7. Track A signs it as the originator by opening this record's pull request. Tracks B and C sign it by approving that pull request, and it is Accepted when both have (Contract Clause 6).
- **Date:** 2026-11-07
- **Decided by:** the team: Track A (originator), Track B, Track C; approved by the instructor, since it changes a scoping condition

## Context
- **Scoping condition 3** (Appendix A §8) says a labeling disagreement "means the rubric is underspecified, so the team fixes it and relabels".
- **After the row freeze (Tue Nov 17), the gold still to be labeled is dev-test** (round 2b, D-042). A rubric rewritten after seeing dev-test disagreements is tuned on the test partition.
- **Silver follows the rubric, and silver is training data.** A rubric change after the freeze would change the training data of rows already frozen (D-042).
- **The team agreed it on Nov 2–3, and PR #12 wrote it into PLAN.md** (§9.5, B7.2 and the risk table). A scoping condition changes only by a signed amendment with the instructor's written approval, so it wasn't in force until now. The change request was issue #22, closed after the instructor's approval; the signatures are recorded here.

## Decision
Amendment 2. In Appendix A §8, scoping condition 3, after "so the team fixes it and relabels", add: "until the row freeze. After it, the rubric is fixed: a criterion below κ 0.70 on the cases labeled after the freeze is reported as a limitation, with its κ, instead of rewritten."

## Alternatives considered
- **Keep condition 3 as signed:** a criterion below 0.70 in round 2b would be rewritten and relabeled after the dev-test charts have been seen.

## Consequences
- **Before the row freeze, nothing changes:** a disagreement still means the rubric is fixed and the cases relabeled.
- **After it, the rubric is fixed.** κ is still reported per criterion, and a criterion below 0.70 is named in the report as a limitation, with its κ.
- **Deliverables, timeline and acceptance criteria don't change.** PLAN.md already says this (PR #12); this record puts it in force.
- **The signed files in `docs/contract/` aren't edited.** The amendment is attached in [`docs/contract/amendments.md`](../contract/amendments.md).
