# D-052: The manifest pins the policy text's full hash, so a fresh clone restores the page

- **Status:** Proposed. It amends [D-038](D-038-pin-check-guards-the-policy-text.md). Track C reviews the schema change.
- **Date:** 2026-11-09
- **Decided by:** Track A (policy steward)

## Context
- **The page is git-ignored** (D-014), so a fresh clone has only `data/policies/manifest.json`, which pins the Oct 29 page's hash.
- **CMS's page bytes have changed since then,** while the policy text hasn't (D-038). A plain run refused the live page, and `parse.load_policy()` couldn't rebuild the trees.
- **D-038's text check needed the pinned page on disk,** to parse it and compare. So the walkthrough tracker's cold run (Nov 3) found that the policy page can't be restored from a fresh clone (WA3).

## Decision
- **`PolicyManifest` gains `policy_text_sha256`:** the full SHA-256 of the parsed policy text (the policy Document's `sha256`), whose first 12 digits every tree cites. The committed manifest records `f1e697369cd1…`, from the Oct 29 page. Its `sha256` and `retrieved_on` don't change, so no tree changes.
- **A pin refuses a page whose policy text doesn't parse.**
- **When the page hash differs, the live text is compared with that hash,** so no page is needed on disk:
  - **the same text passes,** for `--check` and a plain run alike. The pin stands, and nothing is re-pinned;
  - **a plain run with no page on disk** (a fresh clone) saves the download as the page. It never replaces a page that's there;
  - **a different text, or one that doesn't parse, fails** and is kept as a candidate, as before.
- **`parse.pinned_page()` accepts a saved page** whose page hash is the pin's, or whose policy text hashes to `policy_text_sha256`. `load_policy()` always checks the text hash.

## Alternatives considered
- **Commit the page:** it would redistribute CMS's page, including its AMA CPT notice (D-014).
- **Re-pin on each new download:** it changes the retrieval date in every tree's header, and so their hashes and D-035's freeze, for no change in the policy.

## Consequences
- **D-038's "a plain pin still refuses any changed page" no longer holds** for an unchanged text: a plain run passes it, and restores the page when none is on disk. D-038's guarantee, "this exact policy text", now holds without the pinned page.
- **The page on disk may be a later download** than the Oct 29 one. Its policy text, the only part anything uses, is the pinned text.
- **The schema change** re-exports `docs/specs/schemas/PolicyManifest.json`, and `data/data_version.json` records the manifest's new hash.
