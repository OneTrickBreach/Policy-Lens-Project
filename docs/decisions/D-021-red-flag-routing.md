# D-021: Red-flag routing

- **Status:** Accepted
- **Date:** 2026-10-16
- **Decided by:** the team and the originator, at the originator meeting

## Context
- L34220 allows imaging at once when a red flag is present, with no four-week wait.
- Our stakeholder map calls a delayed red-flag case the costliest error (a false hold).
- Red-flag criteria are also where our labels are least validated, since no clinician reviews them (D-020).
- A misread negation ("no numbness; worsening weakness") could hide a real red flag. The case would then fall through to the conservative-care path and become a records request.

## Decision
- **A clearly documented red flag auto-approves at once.** It still has to meet the usual conditions: `OBJECTIVE` or `TEMPORAL` leaves, both verification stages passed, and confidence above the threshold.
- **A possible red flag goes to the nurse** and never becomes `INSUFFICIENT_DOCUMENTATION`. "Possible" means conflicting evidence, or the three extraction samples disagree.

## Alternatives considered
- **Red flags never auto-approve** (proposed by the originator, so that no automated decision rests on our weakest labels). The team kept auto-approval:
  - a doubtful red flag already reaches a nurse quickly;
  - routing every red-flag case to a person would hold back the patients who most need speed;
  - the only automatic path left would run through conservative care, whose "reasonable trial" leaf is likely `JUDGMENT`.

## Consequences
- **Decision rules:** PLAN.md §5 gains a precedence rule, which C10.1 implements.
- **Reporting:** red-flag false holds stay a reported metric.
- **Storyboards:** storyboard 3 (F3) shows both paths.
