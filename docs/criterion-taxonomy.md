# Criterion taxonomy

Every leaf of the criteria tree has exactly one type. The type decides how far automation is allowed to go with that criterion. Internal AND/OR nodes have no type.

| Type | Meaning | Routing |
|---|---|---|
| `OBJECTIVE` | Checkable from structured data or explicit text: a diagnosis, a documented finding, a procedure on record | Can be `MET` and support `AUTO_APPROVE`, if every supporting span passes both verifier stages |
| `TEMPORAL` | Needs duration or date reasoning, for example "conservative management lasting at least four weeks" | Same as `OBJECTIVE`; vague durations ("referred to PT in March") are the main difficulty |
| `JUDGMENT` | Needs clinical judgment, for example whether a trial of conservative management was "reasonable" | **Always escalates** |
| `UNRESOLVABLE` | The policy text is too vague to check at all | **Always escalates** |

## Rules

- Type each criterion from the policy text alone, not from what our data happens to contain.
- When in doubt between `TEMPORAL` and `JUDGMENT`, choose `JUDGMENT`. Mistyping toward automation is the dangerous direction.
- Each leaf also carries a human-verified **claim**: one declarative sentence about the patient, for example "The patient completed at least four weeks of conservative management". Stage 2 tests the evidence against this claim.
- If more than 30% of criteria land in `UNRESOLVABLE`, that is a finding to report, not a failure to hide (PLAN.md §10).
- **Coverage check when criteria are locked:** confirm that at least one approval path in the tree is made only of `OBJECTIVE` and `TEMPORAL` leaves. Otherwise auto-approval is impossible by construction.

*Worked examples from the chosen policy are added when the criteria tree is extracted (Week 6).*
