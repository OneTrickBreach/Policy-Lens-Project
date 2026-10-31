# Policy ingestion (A5.1, A5.3, A6.1)

`policylens/ingest/` turns Medicare LCD L34220 version 40 (D-014) into one policy `Document`. Every criterion's `policy_source` is a span into that document's text (PLAN.md §7.1, D-016). There are two steps: **pin** the page (A5.1), then **parse** it into text with offsets (A6.1).

## The source

- **URL:** `https://www.cms.gov/medicare-coverage-database/view/lcd.aspx?lcdid=34220&ver=40`.
- **The HTML page is the document.** The page's "Download PDF" button builds the PDF in the browser, so there is no fixed PDF to fetch.
- **Identity check.** The page's script states `documentId = 34220;` and `documentVersion = 40;`. A page that states any other document or version, or more than one, is refused: a policy revision is a monitored event (PLAN.md §16), never a silent change.

## Pin (A5.1, `ingest/lcd.py`)

```bash
uv run python -m policylens.ingest.lcd           # fetch, save the page, write the manifest
uv run python -m policylens.ingest.lcd --check   # fetch again; exit 1 unless the hash matches
```

- **What it writes.**
  - The raw page bytes go to `data/policies/L34220-v40.html`. They are git-ignored, so the policy is cited by ID and offsets, never redistributed (D-014).
  - `data/policies/manifest.json` is committed. It is a `PolicyManifest`: ID, URL, version, SHA-256 and retrieval date.
  - A rerun on an unchanged page saves the page again and leaves the manifest, including its retrieval date, as it was. It also deletes any candidate left from an earlier mismatch.
- **What the hash covers (D-026).** The SHA-256 is taken over the page bytes with two per-request values blanked, each matched only inside its tag:
  - every `nonce="…"` attribute value;
  - the value of the `__RequestVerificationToken` hidden input.

  Nothing else is changed. Two downloads on Oct 29 differed only in those values, so the hash of the raw bytes never repeats, but this one does.

## When the page no longer matches

A mismatch means the page changed, not necessarily the policy: a CMS site deploy changes script URLs.
1. **The new page is kept.** `--check`, or a refused pin, saves the new page to `data/policies/L34220-v40.candidate.html` (git-ignored). A pin is refused for a changed hash, or for a page that fails the identity check. The pinned page and the manifest are left untouched.
2. **Compare the policy text.** Parse both pages: the pinned one is checked against the manifest first, and the candidate is parsed as a candidate, without that check. Then compare the two `document_id`s:
   - **the same ID** means only the page around the policy changed. Run `--repin`, and note it in D-026;
   - **a different ID** is a policy revision. Stop, and tell the policy steward.
3. **Re-pin only what was compared.**
   - `--repin <hash>` names the candidate you compared, by at least the first 12 hex characters of the hash the refusal printed. It downloads the page once more, and pins it only if the download, the candidate on disk and that hash all agree. Otherwise it saves the new download as the candidate and stops, so you compare again. Nothing can be re-pinned without someone reading its hash.
   - It copies the previously pinned page to `data/policies/L34220-v40.<first 12 hex of its hash>.html` before replacing it, and deletes the candidate once it is pinned.
   - `--check` never re-pins.

## Parse (A6.1, `ingest/parse.py` and `text/`)

- **Input:** the pinned page, after checking it against the manifest hash, or a candidate page given explicitly (see above). Parsing never touches the network.
- **Sections kept,** selected by element ID:
  - *Coverage Indications, Limitations, and/or Medical Necessity* (`lblCoverageIndication`): red flags, conservative care, degenerative disease;
  - *Associated Information* (`lblAssociatedInformation`): the documentation requirements and the utilization guidelines (repeat imaging).
- **Sections left out:** site navigation, the coding tables (AMA-licensed CPT content stays out of the pipeline, D-014), revision history and bibliography. *Summary of Evidence* and *Analysis of Evidence* argue for the policy rather than set conditions, so they are left out unless A5.2 finds a condition stated only there.
- **How the page is built** (measured Oct 30), which the text format has to handle:
  - *Coverage* is 4 `<p>` elements broken into lines by 47 `<br>`. The 17 red flags sit in 16 inner `<ul>` inside another `<ul>`: 15 hold one item each, and the last holds two.
  - *Associated Information* is a single `<p>` with 22 `<br>`. Its subheadings, "Documentation Requirements" and "Utilization Guidelines", are `<strong>` runs, not heading elements.
- **The text format.** These rules fix the text, and so its `document_id`. Whatever extracts the text must produce exactly this:
  - **Lines.** Each `<br>` ends a line, and so do the end of a `<p>` and the end of a list item. Inline elements (`<strong>`, `<em>`, `<span>`, `<a>`) add no markup: their text joins the line.
  - **Inside a line:**
    - entities are decoded;
    - U+00A0 becomes a plain space;
    - runs of source whitespace (space, tab, CR, LF) become one space;
    - the line is trimmed;
    - the line is NFC-normalized;
    - curly quotes, apostrophes and dashes are kept exactly as written.
  - **Joining lines.** Lines are joined with `\n`, empty lines are dropped, and a blank line (`\n\n`) separates paragraphs and lists. Consecutive list items are separated by a single `\n`, however their lists are nested, and carry **no bullet character and no indentation**. So a quote of several items, such as C4's two red flags, holds only policy words and the newlines between them.
  - **Offsets.** Each line's offsets are recorded as it is appended, so they index the final text by construction. Nothing re-normalizes the text afterwards (D-016).
- **Offset map.** For every line: its `(start, end)` in the text, its section ID and its element index on the page. A span can always be traced back to its place on the page.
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

  One network test (marked `slow`, so CI skips it) fetches twice and checks that both hashes match the manifest. Run it with `uv run pytest -m slow tests/ingest`.
- **A6.1:**
  - a hypothesis test over generated pages (entities, non-breaking spaces, `<br>` runs, nested lists, characters outside the BMP) checks `text[start:end] == line text` for every line span;
  - a test on the pinned page checks the rules above, for example that the red-flag items are consecutive lines with no bullets;
  - re-parsing gives the same `document_id`.

## Open

- **Docling.** PLAN.md §5 names Docling first, but the source turned out to be HTML, and the text format above is ours, not Docling's. Docling would need its output reshaped to that format, and it isn't in `pyproject.toml` (a Track C file). It also pulls in torch and its model packages. Python's built-in `html.parser` can produce the format directly, with no new dependency. Ask Ishan which one to use before starting A6.1; using the built-in parser would need an ADR.
