# D-051: The PAS-shaped response: a FHIR ClaimResponse with review actions A1 and A4 only

- **Status:** Accepted (Nov 9). Track C approved the schema PR, and Track B the mapping PR.
- **Date:** 2026-11-09
- **Decided by:** Track A (policy steward)

## Context
- **D-006:** FHIR R4 in, Da Vinci PAS-shaped out. A9.1: the review actions are certified (A1) and pended (A4) only, and a test proves "not certified" (A3) can never be emitted (D-001).
- **The PAS IG (v2.2.1)** answers a prior authorization request with a `ClaimResponse`. The review action sits on `item.adjudication`, in the `extension-reviewAction` extension, whose `reviewActionCode` holds a code from X12's 306 list. The profile fixes `status: active`, `use: preauthorization` and the adjudication category `submitted`, and allows `outcome` to be only `complete`, `error` or `partial`.
- **X12's code lists are X12's,** and maintained by X12. The policy steward keeps licensed text out of the repository, as with CPT (D-014).

## Decision
- **`schemas/pas.py`'s `PasClaimResponse`** is a PAS-shaped `ClaimResponse`. Its field names are FHIR's, so its JSON is FHIR's, but it is not a conformant PAS bundle: there's no Bundle, no X12 278 mapping and no reason codes.
- **The review action is typed `Literal["A1", "A4"]`.** A response carrying any other code, A3 included, can't be built or parsed.
- **`outcome` is always `complete`.** A pended item is a complete response whose item says A4, since the profile doesn't allow `queued`.
- **Only the two codes and their short labels** ("Certified in total", "Pended") are used. Why a case is pended goes in `processNote` text from the Decision, never in X12 reason codes.
- **Every response carries a decision-support notice** in `processNote`: synthetic case, a recommendation, not a determination (scoping condition 1).

## Alternatives considered
- **Full PAS conformance** (a Bundle, X12 278 fields, reason codes): out of scope, and the reason codes are licensed X12 content.
- **Plain dicts in `api/pas.py`:** the D-001 guard walks `policylens.schemas`, so typing the codes there lets it cover them too.

## Consequences
- **`api/pas.py` maps a `Decision` to it** (A9.1), and the FastAPI service serves it (A10.1).
- **`SCHEMA_VERSION` stays 1.0.0.** The model is new and nothing on disk uses it yet. A bump would change the provenance of every logged decision and fail the README command's comparison. Track C decides when to bump it.
