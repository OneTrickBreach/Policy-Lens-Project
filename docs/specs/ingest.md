# Policy ingestion (A5.1, A5.3, A6.1)

`policylens/ingest/` turns Medicare LCD L34220 version 40 (D-014) into one policy `Document`. Every criterion's `policy_source` is a span into that document's text (PLAN.md §7.1, D-016). There are two steps: **pin** the page (A5.1), then **parse** it into text with offsets (A6.1).

## The source

- **URL:** `https://www.cms.gov/medicare-coverage-database/view/lcd.aspx?lcdid=34220&ver=40`.
- **The HTML page is the document.** The page's "Download PDF" button builds the PDF in the browser, so there is no fixed PDF to fetch.
- **Version check.** The page states `documentVersion = 40;` and LCD ID `L34220`. Any other version is refused: a policy revision is a monitored event (PLAN.md §16), never a silent change.

## Pin (A5.1, `ingest/lcd.py`)

```bash
uv run python -m policylens.ingest.lcd           # fetch, save the page, write the manifest
uv run python -m policylens.ingest.lcd --check   # fetch again; exit 1 unless the hash matches
```

- **What it writes.**
  - The raw page bytes go to `data/policies/L34220-v40.html`. They are git-ignored, so the policy is cited by ID and offsets, never redistributed (D-014).
  - `data/policies/manifest.json` is committed. It is a `PolicyManifest`: ID, URL, version, SHA-256 and retrieval date.
- **What the hash covers (D-026).** The SHA-256 is taken over the page bytes with two per-request values blanked:
  - every `nonce="…"` attribute value;
  - the value of the `__RequestVerificationToken` hidden input.

  Nothing else is changed. Two downloads on Oct 29 differed only in those values, so the hash of the raw bytes never repeats, but this one does.
- **A mismatch means the page changed, not necessarily the policy.** A CMS site deploy changes script URLs. Parse the new page and compare `document_id`s:
  - the same ID means only the page around the policy changed. Re-pin, and note it in D-026;
  - a different ID is a policy revision. Stop and tell the policy steward.

## Parse (A6.1, `ingest/parse.py` and `text/`)

- **Input:** the pinned page, after checking it against the manifest hash. Parsing never touches the network.
- **Sections kept,** selected by element ID:
  - *Coverage Indications, Limitations, and/or Medical Necessity* (`lblCoverageIndication`): red flags, conservative care, degenerative disease;
  - *Associated Information* (`lblAssociatedInformation`): the documentation requirements and the utilization guidelines (repeat imaging).
- **Sections left out:** site navigation, the coding tables (AMA-licensed CPT content stays out of the pipeline, D-014), revision history and bibliography. *Summary of Evidence* and *Analysis of Evidence* argue for the policy rather than set conditions, so they are left out unless A5.2 finds a condition stated only there.
- **Extraction:** Docling's HTML converter (PLAN.md §5), with Unstructured as the fallback. Either one yields ordered blocks: headings, paragraphs, and list items with their depth.
- **Where offsets are made.** Each block is normalized **on its own, before it joins the text**:
  - entities are decoded;
  - non-breaking spaces and whitespace runs become one space, as a browser renders them, and each block is trimmed;
  - the block is NFC-normalized;
  - curly quotes, apostrophes and dashes are kept exactly as written.

  Blocks are then joined, with headings and paragraphs separated by a blank line, and each list item on its own line, prefixed `- ` and indented two spaces per level. Each block's offsets are recorded as it is appended, so they index the final text by construction. Nothing re-normalizes the text afterwards (D-016).
- **Offset map.** For every block: its `(start, end)` in the text, its section ID and its element index on the page. A span can always be traced back to its place on the page.
- **Output.** `Document.build(kind="policy", owner_id="L34220-v40", text=..., source=<URL>)`, saved to `.cache/policy/L34220-v40.document.json`. It is git-ignored like the page itself, and can be rebuilt from the pinned page.
- **Reproducibility.** Re-parsing the pinned page must give the same `document_id`. A criteria tree records it as `policy_document_id`, so a parser change that alters the text is caught by `check_tree` (`docs/specs/verify-span.md`).

## Tests

- **A5.1** (`tests/ingest/test_lcd.py`):
  - only the two values are blanked;
  - pages that differ only there hash the same, and any other changed byte changes the hash;
  - other versions are refused;
  - the committed manifest is a valid `PolicyManifest` for this URL and version;
  - the saved page is git-ignored.

  One network test (marked `slow`) fetches twice and checks that both hashes match the manifest.
- **A6.1:** a hypothesis test over generated blocks (entities, non-breaking spaces, nested lists, characters outside the BMP) checks `text[start:end] == block text` for every block span, plus a check that re-parsing gives the same `document_id`.

## Open

- **Docling's footprint.** It isn't in `pyproject.toml` (a Track C file), and it pulls in torch and its model packages. Its HTML converter should need no layout models; check that at A6.1, then ask Ishan to add the dependency.
