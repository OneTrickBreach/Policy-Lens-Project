# D-035: Criteria tree v1 is frozen

- **Status:** Accepted. Track B and Track C approved PR #6 (Nov 1).
- **Date:** 2026-11-01
- **Decided by:** the policy steward, after Track B's and Track C's approval

## Context
- **A7.1** freezes tree v1, with a sign-off on every node and a labeling rubric per criterion (D-020). The contract's milestone asks for the same: tree v1 frozen, with worked examples and cited authority.
- **D-032** sets how a freeze works: sign-offs cover each node as shown, the hash is recorded, and CI checks it. Track C's eval runner runs a tree past v0 only once it is frozen.

## Decision
- **Tree v1 is frozen** with `tree_sha256` **`c1bdb2801804616143473b4fe88c792ac7bb73311ff3a8e27f64446d6e1faf62`** (`decide.tree_sha256`, the hash every run puts in its `Provenance`).
  - Red flags: `C4.rf_trauma`, `C5.rf_cancer_infection`, `C6.rf_neurologic`.
  - Policy text: `policy:L34220-v40:f1e697369cd1`, LCD L34220 version 40.
  - Files: `criteria_tree.v1.json`, `red_flags.v1.json`, `frozen.json` and `signoffs.v1.json` (16 of 16 nodes signed off by the policy steward), all in `data/criteria/`.
- **What changed from v0.** The structure and IDs are the same. Three claims now say what the rubric says, because stage 2 sees only the claim (`draft.md`, "Changed for tree v1"):
  - C5 adds "a suspected tumor";
  - C8 asks for an order signed and dated by the ordering physician;
  - C9 asks for an examination finding or a neurologic deficit.
- **The labeling rubric** is `rubric.v1.md`, agreed by all three tracks. The policy steward checked it against ACR Low Back Pain, Variants 4 and 6, and it cites ACR by topic and variant only.

## The policy text at the freeze
- **On Nov 1 the live LCD page no longer hashed to the pin.** The comparison in `docs/specs/ingest.md` found the same `document_id`: the policy text is unchanged, and only the page around it differs.
- **The Oct 29 page stays pinned.** A re-pin would stamp a new retrieval date into both trees' headers, for no change in the policy.
- A follow-up to the pin check (Phase 3) lets an unchanged policy text pass.

## Consequences
- **Any change to v1 is a new version, v2, with its own ADR.** CI fails on an edit to the frozen tree, its red flags or its sign-offs, and `sign` refuses v1.
- **Labeling** of gold cases from here on uses v1 and its rubric. Track B merges the rubric into the labeling guide's §6, and the labeling sheets are exported after that.
- **Track C** reruns its systems on v1, and switches its records requests to `criteria/routing.py` in C10.1.
- **Tree v0 stays** in the repo unchanged, for the runs already made on it.
