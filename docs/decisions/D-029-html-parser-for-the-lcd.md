# D-029: The LCD is parsed with Python's built-in HTML parser, not Docling

- **Status:** Proposed. Accepted once Track C, the owner of `pyproject.toml`, agrees.
- **Date:** 2026-10-30
- **Decided by:** Track A (policy steward)

## Context
- **PLAN.md §5 names Docling** (Unstructured as the fallback) for policy parsing. It assumed a PDF.
- **The source is an HTML page** (D-026, `docs/specs/ingest.md`). Its PDF is built in the browser, so no fixed PDF exists.
- **The text format is ours.** `docs/specs/ingest.md` fixes it exactly (lines, blank lines, list items without bullets), because the `document_id` and every offset depend on it.
- **Docling's cost.** It isn't in `pyproject.toml`, a Track C file. It pulls in torch and its model packages, and it emits its own text layout, so its output would still have to be reshaped to our format.

## Decision
- `policylens/ingest/parse.py` reads the two kept sections with the standard library's `html.parser`, and builds the text line by line with `policylens/text/`.
- The parser adds no dependency and downloads nothing.

## Alternatives considered
- **Docling's HTML converter:** what PLAN.md names, but it adds a large dependency on CPU-only machines and a second text layout to undo.
- **BeautifulSoup:** convenient, but still a new dependency, for two elements on one page.

## Consequences
- **PLAN.md §5** says "Docling (Unstructured fallback)". This record covers the difference until PLAN.md is updated.
- **A PDF source** (a future policy, or a fixed PDF of this one) would need its own parser, and this record would be revisited.
- **The parser is now part of the contract.** A parser change that alters the text changes the `document_id`, which `check_tree` catches, and so does `uv run python -m policylens.criteria.tree --check`. That includes a Python update that changes `html.parser`'s behaviour, since `.python-version` pins only 3.12.
