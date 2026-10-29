# Stage 1: span verification (C6.3)

`policylens/verify/span.py` proves that a quote exists verbatim at its offsets, in a document of this case (D-004). It is deterministic and exact: no case folding, no whitespace collapsing, no fuzzy matching (D-016).

| Function | For | Returns |
|---|---|---|
| `verify_candidates(candidates, case)` | the pipeline: an LLM's `EvidenceCandidate`s for one case | `(evidence, rejected)` |
| `verify_candidate(candidate, documents, accepted=None)` | one candidate against the documents it may cite | `Evidence` or `RejectedCandidate` |
| `check_span(span, documents)` | any `SourceSpan` | `None`, or the reason it fails |
| `check_tree(tree, policy)` | A6.2: every node's `policy_source` | `{criterion_id: reason}`, empty when all pass |
| `check_manifest(manifest, case)` | B6.3: every planted span | `[(criterion_id, reason)]` |
| `check_label(label, case)` | B6.5: every labeled span, at import | `[reason]` |

## Rules

- **Same case.** `verify_candidates` lets a candidate cite only `case.documents`. Any other document ID, including another patient's or the policy, is `wrong_case`.
- **Claimed offsets** are optional, because LLMs are poor at counting characters.
  - When given, they must quote the text exactly: `end - start == len(quote)`, `end <= len(text)` and `text[start:end] == quote`. Otherwise the candidate is `offset_mismatch` if the quote occurs elsewhere in that document, and `not_found` if it doesn't.
  - When absent, the quote is placed at its **first occurrence**. Copy-forward text (the `BURIED` injection) repeats sentences on purpose, so the place can differ from the one a labeler marked. **Evidence recall (C7.2) must therefore match a gold span on its document and quote at any occurrence, not on exact offsets.** Stage 2's context window may also differ; that is accepted.
- **Empty quotes** are `not_found`.
- **Duplicates.** Within a case, a second candidate with the same criterion, document, offsets and stance is `duplicate`. The same span with the other stance, or for another criterion, is kept.
- **Unknown criteria.** Stage 1 doesn't know the tree, so it accepts any `criterion_id`. Span extraction (C8.2) drops candidates for criteria that aren't in the tree before stage 1.
- **Output.** Every accepted candidate becomes `Evidence` with `span_verified=True` and stage 2 still `UNCHECKED`. Every rejected one is kept as a `RejectedCandidate`, for audit and the failure taxonomy.

The hypothesis tests check that every accepted span satisfies `text[start:end] == quote` in its own case's document, for any NFC text, including characters outside the BMP. They also found one real bug: Python slicing stops quietly at the end of the text, so `text[0:2]` of a one-character text equals that character. The length check above exists because of it.
