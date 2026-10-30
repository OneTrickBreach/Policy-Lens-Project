# D-026: The policy pin hashes the CMS page with its per-request values blanked

- **Status:** Proposed. Accepted once Track C, the owner of the `PolicyManifest` schema, agrees.
- **Date:** 2026-10-29
- **Decided by:** Track A (policy steward)

## Context
- **What A5.1 requires.** PLAN.md asks for LCD L34220 v40 to be pinned by SHA-256, and "*Done when* the hash is reproducible from the URL". The schema describes `PolicyManifest.sha256` as the hash "of the retrieved document's bytes".
- **The raw bytes never repeat.** On Oct 29, two downloads of the page differed in exactly two kinds of value:
  - a fresh CSP `nonce` on every script tag;
  - a fresh `__RequestVerificationToken` in a hidden form field.

  So a hash of the raw bytes can never be reproduced.
- **There is no fixed PDF.** The page's "Download PDF" button builds the PDF in the browser.

## Decision
- **The pinned hash** is the SHA-256 of the page bytes with those two values blanked, each matched only inside its tag. No other byte is changed (`policylens/ingest/lcd.py`, `docs/specs/ingest.md`).
- **The raw page** is saved locally, git-ignored (D-014). `--check` downloads the page again and compares it with the committed manifest.
- **Measured Oct 29:** pages downloaded at different times, by different clients, all hashed to `4f6df116…6781`.

## Alternatives considered
- **Hash the raw bytes:** what the schema comment says, but no one could ever reproduce it.
- **Hash only the extracted policy text:** this survives CMS site redesigns, but it needs the parser (A6.1) and pins the parser's output rather than the source. The policy `Document`'s own hash already pins that text.
- **The CMS Coverage API:** its LCD endpoint answers HTTP 401 without a token, and the token is issued only on accepting the AMA (CPT), ADA (CDT) and AHA (UB-04) licences (checked Oct 29). CPT content stays out of the pipeline (D-014), so we don't accept them.

## Consequences
- **The schema comment.** `PolicyManifest.sha256` is a normalized-bytes hash, not a raw-bytes hash. Track C should reword the schema comment; no field changes.
- **Site changes.** A CMS deploy (new script URLs or page layout) changes the hash without changing the policy. `--check` then fails, and saves the new page as a git-ignored candidate without touching the pinned one. The steward compares the parsed texts' `document_id`s (`docs/specs/ingest.md`):
  - the same ID means re-pin with a note here. `--repin <hash>` pins only the compared candidate, named by its hash, and keeps the old page as a backup;
  - a different ID means a policy revision.
- **New per-request values.** If CMS adds another one, `--check` fails on every download. The pattern list in `lcd.py` and this record are then updated together.
