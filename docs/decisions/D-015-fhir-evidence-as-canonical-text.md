# D-015: Structured FHIR evidence is cited through a canonical text rendering

- **Status:** Accepted
- **Date:** 2026-10-08
- **Decided by:** Ishan Biswas (Track C)

## Context
`OBJECTIVE` criteria are often checkable from structured data: a Procedure resource for physical therapy, a Condition, a date. But a citation (`SourceSpan`) is a `(document_id, start_char, end_char, quote)` into a text document, and stage 1 verifies it by exact string match.

## Decision
Render each FHIR resource deterministically to a canonical text document with its own ID and content hash. Retrieval, span extraction, and both verifier stages then treat structured and narrative evidence the same way.

## Alternatives considered
- **A second citation type that points at a FHIR path** (resourceType / id / field). It is more FHIR-native, but stage 1, stage 2, and the review report would each need a second code path.

## Consequences
- **One citation shape everywhere.** Span validity stays 1.00 by construction.
- **The renderer becomes a contract.** It must be deterministic and versioned: a change to its output format changes offsets, so the version goes into the document hash.
- **The review report shows rendered text,** with a link back to the source resource.
