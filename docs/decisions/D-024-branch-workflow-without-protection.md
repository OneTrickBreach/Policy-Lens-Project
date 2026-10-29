# D-024: One branch per person, merge commits, and no branch protection on `main`

- **Status:** Proposed. The team works this way since Oct 28 through the shared coding prompt, but PLAN.md §14 says workflow changes need every owner's approval, so it is Accepted once Track A and Track B confirm. PLAN.md §14 and CLAUDE.md are then updated to match.
- **Date:** 2026-10-28
- **Decided by:** Track C (owner of repo tooling); awaiting Track A and Track B

## Context
PLAN.md §14 has one branch per task, squash merges, and a protected `main` (PRs only, green CI, one cross-track approval). Two facts changed that:
- Coding started Oct 28 with everything through Phase 3 due Nov 3.
- GitHub doesn't offer branch protection on a private repository under GitHub Free. The API answers 403: "Upgrade to GitHub Pro or make this repository public".

## Decision
- Each person works on one long-lived branch through Phases 0–3: `track-a`, `track-b`, `track-c`. Each commit starts with its task ID.
- Branches reach `main` with merge commits, not squashes, because the branch lives on after each merge. Track C merges `track-c` into `main` directly at each phase end, with no PR, so the other tracks get its contracts at once. Conflicts are resolved when merging.
- `main` has no branch protection. CI (`.github/workflows/ci.yml`) runs ruff and the fast tests on every push to every branch and on every PR, so a red build is visible even without a PR.

## Alternatives considered
- **GitHub Pro through the Student Developer Pack:** it would enable protection, but protection that demands PRs would block Track C's direct merges.
- **Making the repository public:** it holds the signed contract and NDA, so no.
- **Per-task branches with squash merges (§14 as written):** too much overhead for a five-day sprint, and squashing a long-lived branch rewrites what the next merge builds on.

## Consequences
- Nothing technically stops a red build, or an unreviewed change, from reaching `main`. Each person checks CI before merging, and the phase checkpoint's independent review stands in for cross-track approval.
- PLAN.md §14 is out of date until the pending docs update. Until then, this record wins.
