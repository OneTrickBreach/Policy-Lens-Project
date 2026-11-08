# D-049: Amendment 1: 100 gold cases by Nov 10 and 120 by Nov 24, and the instructor's read access

- **Status:** Accepted (Nov 7). Signed on issue #21 by Tracks B and C on Nov 7, and by Track A as the originator. It changes no scoping condition, so it needs no approval from the instructor (Contract Clause 6).
- **Date:** 2026-11-07
- **Decided by:** the team: Track A (originator), Track B, Track C

## Context
- **Appendix A §5's Nov 10 row asks for 120 gold cases.** Under D-042, the last 20 dev-test gold cases are labeled only after the row freeze (Tue Nov 17), in round 2b (Nov 18–20): labeling them earlier would show those charts to the row owners before their rows freeze. The 40 gold holdout cases are still labeled by Nov 10, by the evaluation steward, as read 1's first step (D-048).
- **The walkthrough (Nov 11) needs the instructor in the repository.** NDA §3 "Access" lets the instructor and teaching assistants see C2 and C3 for grading, but "Storage" names the three parties as its only collaborators.
- **NDA §3's last sentence, read literally, covers development data (C3) too.** The pipeline sends dev case text to its OpenRouter models (D-017), and the team's AI coding assistants work in the repository.

## Decision
Amendment 1, as filed in #21:
1. **Appendix A §5, the Nov 10 row:** "120 gold cases" becomes "100 gold cases (60 dev, 40 holdout)". The Nov 24 row adds "the last 20 dev-test gold cases, labeled after the row freeze (by Nov 20), bringing gold to 120".
2. **NDA §3, "Storage":** "whose only collaborators are the three parties" gains ", and, read-only and for grading, the course instructor and teaching assistants".
3. **NDA §3, "The holdout (C2)", last sentence:** "No other Confidential Information shall be transmitted to any model or external service" becomes "No other holdout material shall be transmitted to any model or external service. Development data (C3) may be processed by the project's pinned models and by the AI coding assistants the team uses in the repository."

## Alternatives considered
- **Label the 20 dev-test cases before Nov 10:** it exposes them to the row owners before the freeze, which D-042 exists to prevent.
- **Rely on "Access" alone for the instructor:** "Storage" would still name only the three parties as collaborators.

## Consequences
- **Gold still totals 120** (80 dev, 40 holdout), as Appendix A §3 says. Read 1, the acceptance criteria and the scoping conditions don't change.
- **Track C adds the instructor as a read-only collaborator** once the username is in (WT1).
- **The holdout's rules don't change:** the hooks keep automated tools out of it, and only holdout case text goes to the pinned models, during the reads.
- **The signed files in `docs/contract/` aren't edited.** The amendment is attached in [`docs/contract/amendments.md`](../contract/amendments.md).
