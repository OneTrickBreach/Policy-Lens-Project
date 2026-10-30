# D-028: Holdout red-flag membership was exposed through PR #1; it is removed from history and disclosed

- **Status:** Accepted
- **Date:** 2026-10-30
- **Decided by:** Devadarshini Pazhanivel Thenmozhi (Track B, data steward)

## Context
- **What was committed.** `data/splits/assignment.v1.json` listed every patient's red-flag `branch`, holdout patients included. In this cohort the branch decides a case's red-flag status, and so predicts its conservative-care and treatment statuses too. That is case-level truth about the holdout (D-008's intent). The Phase 1 independent review found it.
- **Removed from both branches.** On Oct 30 the `branch` field was removed from every version of the file in the history of `track-b` and `b/B6.4-first-20-cases`, and both were force-pushed.
- **Still visible through PR #1.** PR #1 (Phase 0) was opened from `track-b` before the rewrite, while the commits holding the old file were pushed to it. GitHub keeps the commits a PR has pointed at, so the old file stays visible through PR #1, which is now closed.
- **Nowhere else.** No PR was opened from `b/B6.4-first-20-cases`, and the repository has no forks.

## Decision
- **Treat it as exposed.** Holdout red-flag membership counts as exposed to everyone with access to the repository: the three team members (it is private). No GitHub support purge is requested for now.
- **No re-draw.** The holdout is not re-drawn. The exposure is disclosed instead, because a re-draw after Phase 1 cases have been read would itself break "assigned before anyone reads a case" (PLAN.md §9.4).
- **No branch in the record.** The committed assignment holds no branch from now on (`docs/specs/cases-splits.md`). The branch stays in the git-ignored `data/synthea/output/facts.jsonl`, which is treated like the holdout.

## Alternatives considered
- **Re-draw the holdout with a new seed:** removes the exposure, but the validation cases already generated and read were drawn from the same assignment. A re-draw would move patients across partitions after that reading.
- **Ask GitHub support to purge PR #1's cached commits:** possible later, if the repository is ever shared beyond the team. Not needed while it is private to the three of us.

## Consequences
- **Datasheet (B12.1).** It states that holdout red-flag membership was visible to the team from Oct 29 to Oct 30, through PR #1.
- **Read #1 pre-registration.** It notes the same, so the holdout reads are interpreted with it in mind.
- **Nobody used it.** Nothing in the pipeline reads the assignment's branch: it was never an input to any system.
- **Clones.** Anyone who fetched `track-b` or `b/B6.4-first-20-cases` before the rewrite resets to the new tips (the steps are in the PR text).
