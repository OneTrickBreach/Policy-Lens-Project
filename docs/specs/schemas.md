# Schemas (C5.4)

The contract between tracks is [PLAN.md §7](../../PLAN.md#7-contracts-schemas-and-data-formats), implemented in `policylens/schemas/` (Pydantic v2, `extra="forbid"`, `SCHEMA_VERSION = "1.0.0"`). Import everything from `policylens.schemas`.

## Checks beyond the §7.3 list

Each follows from §7.1, §7.2 or §9.3 and has a test. **Track A and Track B: please confirm these in review.**

| Model | Check | From |
|---|---|---|
| `Document` | `text` is NFC, LF-only and non-empty; `sha256` matches it; `document_id` is `<kind>:<owner_id>:<sha256[:12]>` | §7.1, D-016 |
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

## Helpers

- `Document.build(kind=, owner_id=, text=, source=, case_id=, renderer_version=)` fills in `sha256` and `document_id`.
- `Document.span(start, end)` returns the `SourceSpan` quoting `text[start:end]`.
- `CriteriaTree.nodes()`, `.leaves()`, `.node(id)`, `.is_signed_off()`; `Criterion.walk()`.
- `PARequest.document(id)`; `Evidence.qualifies` (passed both stages).

## Changing a schema

A change is a contract change: its own `schema/` PR, reviewed by every affected owner, with `SCHEMA_VERSION` bumped (minor for an added optional field, major for anything else). `tests/schemas/test_contract_guards.py` fails until the JSON Schemas in `docs/specs/schemas/` are re-exported with `uv run python -m policylens.schemas.export`, so the exported diff is always reviewed.

**Not here yet:** the PAS-shaped response (`schemas/pas.py`). §6 lists it, but §7 defines no PAS model, so A9.1 adds it through a schema PR.
