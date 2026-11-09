# D-038: The pin check guards the policy text, not the page around it

- **Status:** Accepted. Track C agreed, and Track B approved PR #7 (Nov 1). Amended by [D-052](D-052-policy-text-hash-restores-the-page.md) (Nov 9): the manifest records the policy text's full hash, so the text is compared without the pinned page, and a plain run passes an unchanged text, restoring the page in a fresh clone.
- **Date:** 2026-11-01
- **Decided by:** Track A (policy steward)

## Context
- **What the pin covers.** It hashes the CMS page with its two per-request values blanked (D-026). The `--check` step failed on any other byte change, and a person then compared the policy text by hand.
- **What happened on Nov 1.** The live page changed outside the policy text; the `document_id` was the same (D-035). Re-pinning would stamp a new retrieval date into every tree's header: v0 would stop rebuilding byte-identically, and frozen v1 would no longer match its rebuild. So the Oct 29 pin stayed.
- **The result.** `--check`, and its network test, now failed on every CMS site change. A check that always fails gets ignored, and then a real revision could slip by.

## Decision
- **The comparison is automatic.** When the page hash differs, `--check` parses the live page and the pinned page and compares the full SHA-256 of the two policy texts, not just the 12-digit prefix in their `document_id` (Track C's review):
  - **the same text passes,** printing both hashes, and the pin stands;
  - **a different text fails,** as a policy revision for the policy steward;
  - **a text that can't be compared fails** as before: the pinned page is missing or doesn't match the manifest, or a page doesn't parse.
- **A plain pin is unchanged:** it still refuses any changed page. `--repin` stays for when the steward decides a re-pin is needed.
- **The network test** checks that two fetches hash the same, and that the live policy text is the one every committed tree cites.

## Alternatives considered
- **Re-pin on every page change:** it changes the trees' headers, and so their hashes, for no change in the policy.
- **Leave `--check` failing:** the monitor would cry wolf.

## Consequences
- **The guarantee is now "this exact policy text"**, not "these exact page bytes". The pinned page is still kept as the archived copy, with its hash in the manifest.
- **Nothing pinned or frozen changes.** The manifest, the pinned page, both trees and D-035's hash stay as they are.
