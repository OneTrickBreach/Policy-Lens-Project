# D-019: Generated case text is committed to git

- **Status:** Accepted
- **Date:** 2026-10-12 (proposed); 2026-10-16 (accepted at the originator meeting)
- **Decided by:** proposed by Ishan Biswas (Track C); accepted by the team and the originator

## Context
- Gold labels and manifests store character offsets into each case's note and rendered FHIR text.
- Notes come from an API model (D-017), which cannot reproduce text bit for bit even with a fixed seed, and free models may be retired.
- The proposal's governance appendix says generated data is "regenerated from seeds rather than committed." That holds for Synthea output but not for LLM-written notes.

## Decision
- Commit case files (`data/cases/dev/`, `data/cases/holdout/`) and manifests as JSONL. They are synthetic text, a few MB in total.
- Raw Synthea output stays git-ignored and is regenerated from the recorded seed.
- The holdout case directory is guarded like the holdout label files (D-008).

## Alternatives considered
- **Regenerate notes from the LLM cache:** works only while the cache survives, and the cache is git-ignored.
- **Store cases as release artifacts outside git:** more moving parts for no benefit while the repo is private.

## Consequences
- Every gold offset stays valid forever.
- The final report should describe this, not the "regenerated from seeds" wording.
