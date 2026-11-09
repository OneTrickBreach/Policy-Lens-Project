# Policy ingestion (A5.1, A5.3, A6.1)

**Status (Nov 9):** Done.
- The Oct 29 pin stands (A5.1, D-026). `--check` passes on the live page, whose policy text hasn't changed (D-038).
- The parse (A6.1) gives one policy `Document`, with every line's offsets.
- WA3 (D-052) adds restoring the git-ignored page in a fresh clone.
- Nothing else is planned, unless `--check` reports a policy revision.

`policylens/ingest/` turns Medicare LCD L34220 version 40 (D-014) into one policy `Document`. Every criterion's `policy_source` is a span into that document's text (PLAN.md §7.1, D-016). There are two steps: **pin** the page (A5.1), then **parse** it into text with offsets (A6.1).

## The source

- **URL:** `https://www.cms.gov/medicare-coverage-database/view/lcd.aspx?lcdid=34220&ver=40`.
- **The HTML page is the document.** The page's "Download PDF" button builds the PDF in the browser, so there is no fixed PDF to fetch.
- **Identity check.** The page's script states `documentId = 34220;` and `documentVersion = 40;`. A page that states any other document or version, or more than one, is refused: a policy revision is a monitored event (PLAN.md §16), never a silent change.

## Pin (A5.1, `ingest/lcd.py`)

```bash
uv run python -m policylens.ingest.lcd           # fetch, save the page, write the manifest
uv run python -m policylens.ingest.lcd --check   # fetch again; exit 1 unless the policy text matches
```

- **What it writes.**
  - The raw page bytes go to `data/policies/L34220-v40.html`. They are git-ignored, so the policy is cited by ID and offsets, never redistributed (D-014).
  - `data/policies/manifest.json` is committed. It is a `PolicyManifest`: ID, URL, version, the page's SHA-256, the policy text's full SHA-256 (`policy_text_sha256`, D-052), and the retrieval date. A page whose policy text doesn't parse is never pinned.
  - A rerun on an unchanged page saves the page again and leaves the manifest, including its retrieval date, as it was. It also deletes any candidate left from an earlier mismatch.
- **In a fresh clone (WA3, D-052).** The page is git-ignored, so a clone has only the manifest, and CMS's page bytes have changed since the Oct 29 pin. A plain run restores the page from a download whose policy text hashes to `policy_text_sha256`, and leaves the manifest as it is. A download with another text isn't restored: it's kept as a candidate, as below. Only rebuilding the criteria trees needs the page. The README command doesn't.
- **What the hash covers (D-026).** The SHA-256 is taken over the page bytes with two per-request values blanked, each matched only inside its tag:
  - every `nonce="…"` attribute value;
  - the value of the `__RequestVerificationToken` hidden input.

  Nothing else is changed. Two downloads on Oct 29 differed only in those values, so the hash of the raw bytes never repeats, but this one does.

## When the page no longer matches

A mismatch means the page changed, not necessarily the policy: a CMS site deploy changes script URLs.

**The policy text itself is compared (D-038, D-052).** When the hash differs, the live page is parsed, and its policy text's full SHA-256 is compared with the manifest's `policy_text_sha256`, so the pinned page needn't be on disk:
- **The same text passes,** for `--check` and a plain run alike. It prints both page hashes, and the pin stands. Nothing is re-pinned: a re-pin would stamp a new retrieval date into every tree's header (D-035). A plain run saves the download as the page only when no page is on disk, which is the fresh-clone case; it never replaces one.
- **A different text fails.** That is a policy revision, so tell the policy steward.
- **A page whose text doesn't parse also fails.** Then follow the steps below.

A changed policy text is never pinned without these steps:

1. **The new page is kept.** `--check`, or a refused pin, saves the new page to `data/policies/L34220-v40.candidate.html` (git-ignored). A pin is refused for a changed hash, or for a page that fails the identity check. The pinned page and the manifest are left untouched.
2. **Compare the policy text.** Parse both pages: the pinned one is checked against the manifest first, and the candidate is parsed as a candidate, without that check. Then compare the two `document_id`s:
   - **the same ID** means only the page around the policy changed. Run `--repin`, and note it in D-026;
   - **a different ID** is a policy revision. Stop, and tell the policy steward.
3. **Re-pin only what was compared.**
   - `--repin <hash>` names the candidate you compared, by at least the first 12 hex characters of the hash the refusal printed. It downloads the page once more, and pins it only if the download, the candidate on disk and that hash all agree. Otherwise it saves the new download as the candidate and stops, so you compare again. Nothing can be re-pinned without someone reading its hash.
   - It copies the previously pinned page to `data/policies/L34220-v40.<first 12 hex of its hash>.html` before replacing it, and deletes the candidate once it is pinned.
   - `--check` never re-pins.

## Parse (A6.1, `ingest/parse.py` and `text/`)

- **Input:** the saved page, checked against the manifest: its page hash must be the pin's, or, for a page a fresh clone restored, its policy text must hash to `policy_text_sha256` (D-052). The parsed text is always checked against that hash too. Or a candidate page given explicitly (see above). Parsing never touches the network.
- **Sections kept,** selected by element ID:
  - *Coverage Indications, Limitations, and/or Medical Necessity* (`lblCoverageIndication`): red flags, conservative care, degenerative disease;
  - *Associated Information* (`lblAssociatedInformation`): the documentation requirements and the utilization guidelines (repeat imaging).
- **Sections left out:** site navigation, the coding tables (AMA-licensed CPT content stays out of the pipeline, D-014), revision history and bibliography. *Summary of Evidence* and *Analysis of Evidence* argue for the policy rather than set conditions, so they are left out unless A5.2 finds a condition stated only there.
- **How the page is built** (measured Oct 30), which the text format has to handle:
  - *Coverage* is 4 `<p>` elements broken into lines by 47 `<br>`. The 17 red flags sit in 16 inner `<ul>` inside another `<ul>`: 15 hold one item each, and the last holds two.
  - *Associated Information* is a single `<p>` with 22 `<br>`. Its subheadings, "Documentation Requirements" and "Utilization Guidelines", are `<strong>` runs, not heading elements.
- **The parser** is Python's built-in `html.parser` (D-029). It walks the two sections and hands each line to `policylens/text/`, which builds the text and records the offsets.
- **The text format.** These rules fix the text, and so its `document_id`:
  - **Lines.**
    - A `<br>` ends a line, and so do the start and end of `<p>`, `<li>`, `<div>`, `<tr>`, `<td>`, `<th>`, headings and lists. So a list after an unclosed `<p>` still starts after a blank line.
    - Inline elements (`<strong>`, `<em>`, `<span>`, `<a>`) add no markup: their text joins the line.
    - The text of `<script>` and `<style>` elements, and comments, is never kept.
  - **Inside a line:**
    - entities are decoded;
    - U+00A0 becomes a plain space, and so does every character `str.splitlines` would split on (U+000B, U+001C–U+001E, U+0085, U+2028, U+2029);
    - runs of source whitespace (space, tab, CR, LF, form feed) become one space;
    - the line is trimmed;
    - the line is NFC-normalized;
    - curly quotes, apostrophes and dashes are kept exactly as written.
  - **Joining lines.** Lines are joined with `\n`, empty lines are dropped, and a blank line (`\n\n`) separates paragraphs and lists. Consecutive list items are separated by a single `\n`, however their lists are nested, and carry **no bullet character and no indentation**. So a quote of several items, such as C4's two red flags, holds only policy words and the newlines between them.
  - **Offsets.** Each line's offsets are recorded as it is appended, so they index the final text by construction. Nothing re-normalizes the text afterwards (D-016).
- **Offset map.** For every line: its `(start, end)` in the text, its section ID, and the page line and column of its first visible character, counting lines by `\n`. Leading whitespace is skipped, whether written as itself (U+00A0 and U+3000 included) or as any character reference that decodes to whitespace. A reference is always read whole, so `&#321;` is never taken for `&#32` and a `1`. A span can always be traced back to its place on the page.
- **Malformed pages.**
  - A kept section that appears twice, isn't a `<span>`, is missing, or never closes is refused. A section that never closes would carry the rest of the page, coding tables included, into the text.
  - A stray `</span>` inside a section would end it early, and that can't be detected in general. On the pinned page, the page test checks how each section ends, and `check_tree` would catch any clause lost that way.
- **Output.** `Document.build(kind="policy", owner_id="L34220-v40", text=..., source=<URL>)`, saved to `.cache/policy/L34220-v40.document.json`. It is git-ignored like the page itself, and can be rebuilt from the pinned page.
- **Reproducibility.** Re-parsing the pinned page must give the same `document_id`. A criteria tree records it as `policy_document_id`, so a parser change that alters the text is caught by `check_tree` (`docs/specs/verify-span.md`).

## Tests

- **A5.1** (`tests/ingest/test_lcd.py`):
  - only the two values are blanked; another form field's value is kept;
  - a property test: changing any one byte outside the two values changes the hash;
  - other documents and versions are refused, including a page that states two;
  - a changed page is saved as a candidate, with the pin untouched;
  - `--repin` pins only the candidate named by its hash: a wrong hash, a missing candidate or a download that changed again is refused. It keeps the old page and deletes the candidate. `--check` never re-pins, even with a matching candidate on disk;
  - a page with the wrong identity is never pinned, by any command;
  - the committed manifest is a valid `PolicyManifest` for this URL and version;
  - the saved, candidate and backup pages are git-ignored.

  - `--check` passes when only the page around the policy changed, with or without the pinned page on disk, and fails when the policy text changed or doesn't parse (D-038, D-052);
  - a plain run never re-pins or replaces the page for an unchanged text. With no page on disk, as in a fresh clone, it restores the page from a download of the pinned text, never from a changed one (WA3);
  - a pin records the policy text's full hash, and refuses a page whose text doesn't parse. The committed manifest's hash is the one every tree cites by its first 12 digits.

  One network test (marked `slow`, so CI skips it) fetches twice and checks three things: both fetches hash the same, the live policy text is the one every committed tree cites, and its full hash is the manifest's. Run it with `uv run pytest -m slow tests/ingest`.
- **A6.1:**
  - **A hypothesis test over generated pages.** They include escaped `<`, `>` and `&`, `&nbsp;`, `&rsquo;`, CR and LF inside lines, U+000B, nested lists, and characters outside the BMP. The test checks the whole text, separators included, against a rebuild from the generated lines, and that every line's span quotes its line. Line content uses `normalize_line`, which has its own case-by-case tests;
  - **an exact-output test** on a small page shaped like the CMS one;
  - **edge cases:** scripts, styles and comments; a list after an unclosed `<p>`; table cells; a section that never closes; page positions after leading whitespace written as entities, and at entities that only look like whitespace (`&#321;`, `&#x20AC;`);
  - **a test on the pinned page** (it runs where the page is; CI has no copy): the red-flag items are 17 consecutive lines with no bullets, and each section ends where it should;
  - **re-parsing** gives the same `document_id`.

## Decided

- **Parser:** the built-in `html.parser`, not Docling (D-029, proposed until Track C agrees).
- **Characters a `Document` refuses or other tools split on:** they become a space, and a stray byte-order mark is dropped, before a line joins the text. `Document` itself still accepts U+000B and U+001C–U+001E (`docs/specs/schemas.md`); that is for Track C to decide.
