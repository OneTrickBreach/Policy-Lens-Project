# Decision records

Every non-obvious choice gets a short record: context, decision, alternatives, consequences. These are the answers to "why did you do it this way?" in reviews, the final presentation, and interviews.

## Index

| ID | Decision | Status |
|---|---|---|
| D-001 – D-013 | The founding decisions (never deny, absence ≠ not met, two-stage verification, structural confidence, holdout read twice, …) | Frozen; recorded in [PLAN.md §8](../../PLAN.md#8-decisions-already-made) |
| [D-014](D-014-policy-source-medicare-lcd.md) | Primary policy source: Medicare LCD L34220 instead of a commercial guideline | Proposed, awaiting team confirmation |
| [D-015](D-015-fhir-evidence-as-canonical-text.md) | Structured FHIR evidence is cited through a canonical text rendering | Accepted |

## Adding a record

1. Copy [`template.md`](template.md) to `D-NNN-short-title.md`, using the next free number.
2. Keep it short: about 5 to 15 lines of substance.
3. Add a row to the index above in the same pull request.
4. Never edit an accepted record's decision. Supersede it with a new record and link both ways.
