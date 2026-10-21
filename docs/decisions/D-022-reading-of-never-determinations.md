# D-022: How we read "decision support only, never determinations"

- **Status:** Proposed, awaiting the instructor's confirmation
- **Date:** 2026-10-16
- **Decided by:** the team and the originator, at the originator meeting

## Context
- The instructor approved PolicyLens on the scoping condition "Decision support only, never determinations." The contract quotes it word for word and makes it a term (Appendix A, §8.1).
- In Medicare Advantage, approvals are determinations too. So the condition could be read as ruling out auto-approval, not only denials.

## Decision
- **We read the condition as barring automated adverse determinations.**
  - No output denies or restricts care. A case is approved, escalated to a person, or returned with a records request, and only the plan physician may deny.
  - Auto-approval of clearly qualifying cases stays; it is the system's purpose.
- **Teja asked the instructor to confirm this reading by email on Oct 16.**

## Alternatives considered
- **No auto-approval at all:** this makes coverage, our headline metric, zero by design. Every case would need a nurse.

## Consequences
- If the instructor confirms, this record becomes Accepted.
- If he reads the condition as also ruling out auto-approval, the specification is amended (Contract Clause 6; Appendix A, Sections 2, 4 and 7):
  - escalation quality and the citation metrics become the headline;
  - `AUTO_APPROVE` is evaluated only as a recommendation.
