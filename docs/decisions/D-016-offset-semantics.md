# D-016: Character offsets are code points into NFC, LF-normalized text

- **Status:** Accepted
- **Date:** 2026-10-12
- **Decided by:** Ishan Biswas (Track C)

## Context
Stage 1 checks that a quote equals `document.text[start:end]`. PLAN.md D-004 says to track offsets "from day one", but nothing defined what an offset counts. Several things silently break it:
- Git on Windows (`core.autocrlf=true`) converting LF to CRLF
- Python's text-mode newline translation
- JavaScript indexing strings in UTF-16 units
- PDF ligatures and smart quotes

## Decision
- An offset is a Python string index (Unicode code point) into the document's stored `text`.
- `text` is UTF-8 decoded, NFC-normalized, and uses LF newlines. Files are read with `newline=""`, and stored text is never re-normalized.
- Every transform carries an offset map.
- `document_id` embeds the first 12 hex characters of the text's SHA-256, so any change to the text changes the ID.

## Alternatives considered
- **Byte offsets:** stable, but awkward in Python and in models' outputs.
- **Fuzzy quote matching:** hides the very errors stage 1 exists to catch.

## Consequences
- `.gitattributes` forces LF on every text file.
- The review report converts code-point offsets to UTF-16 before highlighting.
- Property tests check `text[start:end] == quote` for every produced span.
