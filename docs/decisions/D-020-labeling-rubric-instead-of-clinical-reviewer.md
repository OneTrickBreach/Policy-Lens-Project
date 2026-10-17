# D-020: A labeling rubric per criterion, instead of a clinical reviewer

- **Status:** Accepted
- **Date:** 2026-10-16
- **Decided by:** the team and the originator, at the originator meeting

## Context
- The instructor's third scoping condition reads "clinical reviewer should be confirmed before kickoff." On Oct 13 the instructor asked for a definite yes or no by Oct 19.
- No clinician is confirmed. The proposal planned team adjudication of the 25 hardest gold cases as the fallback.
- A clinician would add two things:
  - judgment on hard cases, which is mostly reading comprehension that the three of us can do;
  - validation of how we read the policy. That is about 8 to 10 decisions, and they can be made once.

## Decision
- **The answer to the instructor is no.**
- **Interpretation is settled once per criterion, at tree freeze (Oct 27), in a written labeling rubric.** For each criterion it states:
  - what counts as `MET` and as `NOT_DOCUMENTED`;
  - two or three worked examples, including the likeliest near-miss;
  - its authority: the LCD clause where it is explicit, the ACR Appropriateness Criteria where the LCD is silent.
- **A labeling disagreement means the rubric is underspecified:** we fix the rubric and relabel.
- **A criterion whose rubric needs clinical judgment** is typed `JUDGMENT` or `UNRESOLVABLE`, so it always escalates.

## Alternatives considered
- **Per-case team adjudication only** (the proposal's fallback): unrecorded, and hard to check later.
- **Waiting for a clinician:** it would block labeling with no end date.

## Consequences
- **Rubric:** it ships with tree v1 (PLAN.md §3, §9.5, A7.1).
- **Reporting:** κ is reported per criterion. The model card states plainly that no clinician reviewed the labels.
- **ACR criteria:** they are read by people only, never sent to a model (D-014).
- **Outreach:** it continues with a smaller ask: about 20 minutes in November on the written rubric. A yes amends the contract (Appendix A, §8.3).
