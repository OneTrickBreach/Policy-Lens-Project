# Schemas (C5.4)

The contract between tracks is [PLAN.md §7](../../PLAN.md#7-contracts-schemas-and-data-formats), implemented in `policylens/schemas/` (Pydantic v2, `extra="forbid"`, `SCHEMA_VERSION = "1.0.0"`). Import everything from `policylens.schemas`.

## Checks beyond the §7.3 list

Each follows from §7.1, §7.2 or §9.3 and has a test. **Track A and Track B: please confirm these in review.**

| Model | Check | From |
|---|---|---|
| `Document` | `text` is NFC, LF-only and non-empty, with no byte-order mark, U+2028, U+2029 or U+0085 (other tools rewrite them, shifting offsets); `sha256` matches it; `document_id` is `<kind>:<owner_id>:<sha256[:12]>` | §7.1, D-016 |
| `SourceSpan`, `EvidenceCandidate`, `InjectionManifest` | offsets and `seed` are strictly integers (`True` and `"0"` are refused) | §7.1 |
| `CriterionResult` | `MET` has qualifying `SUPPORTS` and no qualifying `REFUTES`; `NOT_MET` the reverse ("qualifying" = verified and `ENTAILED`) | §5 decision rules |
| `Decision` | `AUTO_APPROVE` has at least one `MET` result | §5 rule 1 |
| scores | `support_score`, `confidence` and its components lie in [0, 1] and are not booleans | §7.3 |
| `Provenance` | `schema_version` is `X.Y.Z`; `tree_version` is `v<N>` | §7.2 |
| `Document` | `case_id` is `None` exactly for policy documents; `fhir_resource` needs `renderer_version` | §7.2, D-015 |
| `PARequest` | at least one document; every document is a chart document of this case; document IDs unique | §7.2 same-case rule |
| `CriteriaTree` | `tree_version` is `v<N>`; every node's `policy_source` is in the policy document; sign-offs name real nodes, once each | §7.2 |
| `Criterion` | a leaf's `claim` is non-empty | §1, criterion taxonomy |
| `Evidence` | `verifier` is `None` exactly when `UNCHECKED` | §7.2 field note |
| `CriterionResult` | its evidence and rejected candidates belong to its criterion | §7.2 |
| `Decision` | one result per criterion | §7.2 |
| `PlantedSpan` | a near-miss (by role or injection) has a `template_id` | §9.3 |
| `GoldLabel` | `adjudicated` is true exactly when `adjudicator` is set | §9.5 |
| `PolicyManifest` | the §7.4 manifest: `id` is `"LCD L34220"`, `sha256` is 64 hex | §7.4 |

## Open questions for review

- **Track A:** should a leaf's `text` equal its `policy_source.quote`? (Not enforced.)
- **Track A:** does every leaf need a non-empty `claim`, even an `UNRESOLVABLE` one? (Enforced now; say if it should not be.)
- **Track B:** can an adversarial (fragmented-care) case end up with no documents at all? `PARequest` needs at least one.
- **Track B:** may a gold `MET` label have no evidence spans? (Not enforced.)
- **Plan (C10.1):** §7.3 says `NOT_DOCUMENTED` has "no verified evidence"; §5 says "no surviving evidence". A planted near-miss passes stage 1 but fails stage 2, so under §7.3 it can't stay on a `NOT_DOCUMENTED` result for audit. The schema follows §7.3 until the plan settles it.

## Helpers

- `canonical_text(raw)` turns freshly made text (a generated note, a rendered resource) into what a `Document` stores. Use it before any offsets exist.
- `Document.build(kind=, owner_id=, text=, source=, case_id=, renderer_version=)` fills in `sha256` and `document_id`.
- `Document.span(start, end)` returns the `SourceSpan` quoting `text[start:end]`.
- `CriteriaTree.nodes()`, `.leaves()`, `.node(id)`, `.is_signed_off()`; `Criterion.walk()`.
- `PARequest.document(id)`; `Evidence.qualifies` (passed both stages).
- Never move a span with `model_copy(update=...)`: Pydantic skips validation there. Build a new one with `Document.span()`.

## Changing a schema

A change is a contract change: its own `schema/` PR, reviewed by every affected owner, with `SCHEMA_VERSION` bumped (minor for an added optional field, major for anything else). `tests/schemas/test_contract_guards.py` fails until the JSON Schemas in `docs/specs/schemas/` are re-exported with `uv run python -m policylens.schemas.export`, so the exported diff is always reviewed.

**Not here yet:** the PAS-shaped response (`schemas/pas.py`). §6 lists it, but §7 defines no PAS model, so A9.1 adds it through a schema PR.
