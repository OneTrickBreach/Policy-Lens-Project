# D-032: A sign-off covers the node as shown, and a frozen tree's hash is checked in CI

- **Status:** Accepted. Track C agreed on Oct 31, Track B by approving PR #6 on Nov 1.
- **Date:** 2026-10-31
- **Decided by:** Track A (policy steward)

## Context
- **A7.1 asks for** a `NodeSignoff` per node, a re-confirmed coverage check, `criteria_tree.v1.json` frozen with its hash recorded, and the labeling rubric (D-020). It is done once Tracks B and C have reviewed it. Any later change is a new version with an ADR.
- **`NodeSignoff`** (Track C's schema) records who and when, not what was signed. The sign-off is iterative: a rejected node is edited and reviewed again, so a sign-off must not silently carry over to a changed node.
- **The coverage check** in `data/criteria/draft.md` was checked by hand against Track C's tree walk.

## Decision
- **What a sign-off covers.** `criteria/verify_cli.py` stores, next to each `NodeSignoff`, a SHA-256 of the node as the session showed it: ID, operator, span (document ID, offsets, quote), type, claim, red-flag mark and children's IDs. The fingerprints are kept in `data/criteria/signoffs.v1.json`. Any change to the node, or new policy text, voids its sign-off, and the node comes up again.
- **The coverage table as code.** Each row of `draft.md`'s table runs through `decide.status_outcome`. A test keeps each row's changed statuses, outcome and requested leaves equal to the table.
- **Freezing.**
  - **When it runs.** It runs last, after the rubric is written and Tracks B and C have reviewed the v1 source and its sign-offs. A fix asked for after the freeze would be v2.
  - **What it refuses.** It is refused unless every node is signed off as it now stands and coverage passes.
  - **What it records.** `data/criteria/frozen.json` records, per version: `tree_sha256` (the hash runs put in `Provenance`, `decide.tree_sha256`), the red flags, the policy document ID and the date. The `tree_sha256` is also written into the ADR that records the freeze.
- **What guards a frozen version.**
  - Freezing different content under the same version is refused. That includes the red flags, which `tree_sha256` doesn't cover.
  - `sign` refuses a frozen version.
  - A CI test fails when any of these happens:
    - a tree file past v0 has no entry in `frozen.json`;
    - a frozen tree, its red flags or its sign-off record no longer match the entry;
    - a node lacks a sign-off;
    - the hash isn't written in an ADR.
  - **Still possible.** These are all files in the repo, so editing every one of them in the same commit would pass CI. It would show in review as a change to a frozen version and to an accepted ADR.
- **`verified_by`** is always the role "policy steward". The tool takes no name.

## Alternatives considered
- **A `node_sha256` field on `NodeSignoff`:** cleaner, but a schema change (Track C, its own PR). It can replace the side file later.
- **Hashing the JSON file:** it would change with formatting. `tree_sha256` ties each run's `Provenance` to the frozen tree.

## Consequences
- **Any change after the freeze** is v2, with an ADR, and every run says which tree it used.
- **The sign-off record is committed** with v1, and CI checks it against the frozen tree, so the review can be audited node by node.
- **Track C:** the eval runner refuses a scored run on a tree past v0 that isn't in `frozen.json`, or whose hash or red flags differ from its entry (on `main`, C7.2).
