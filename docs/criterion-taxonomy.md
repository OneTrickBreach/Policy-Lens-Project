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
- If more than 30% of criteria land in `UNRESOLVABLE`, that is a finding to report, not a failure to hide (PLAN.md §16).
- **Coverage check when criteria are locked:** confirm that at least one approval path in the tree is made only of `OBJECTIVE` and `TEMPORAL` leaves. Otherwise auto-approval is impossible by construction.

## L34220 examples

From the A5.2 draft (`data/criteria/draft.md`); final with tree v1.

| Type | Leaf | Policy text | Why |
|---|---|---|---|
| `OBJECTIVE` | `C6.rf_neurologic` | the red flags from "Saddle anesthesia" through "Other nerve root compromise" | a documented finding; the rubric defines "clinically significant" and "other nerve root compromise" |
| `OBJECTIVE` | `C8.signed_order` | "An attending/treating physician’s order is required for each test. The order must be properly signed and dated." | an order, its signature and its date are in the record or not |
| `TEMPORAL` | `C2.conservative_mgmt` | "the patient has not responded to a reasonable trial of conservative management lasting at least four weeks" | a duration check. "Started PT last week" is the near-miss, and "referred to PT in March" the vague duration |
| `JUDGMENT` | `C13.repeat_mri_needed` | "… comparative test results were needed to make a more definitive treatment decision" | whether a comparison is needed is a clinical call |
| `UNRESOLVABLE` | none in the draft | "a major neurological problem", from the first red-flag sentence, probably would be | too vague to check from a chart. It is reported as an open question in the draft |

**A provisional call on "when in doubt, choose `JUDGMENT`".**
- **Why `TEMPORAL`.** "A reasonable trial" sounds like judgment. But acceptance criterion 5 and feature F3 of the spec need a missing conservative-care record to produce a documentation request naming this criterion, and a `JUDGMENT` leaf can never be `NOT_DOCUMENTED`. So the draft types C2 `TEMPORAL`, and settles "reasonable" once, in the rubric (D-020): any conservative care lasting at least four weeks, **with the chart documenting that symptoms persisted**. Silence about the response is `NOT_DOCUMENTED`, never `MET`.
- **Who decides.** The team decides at tree freeze (A7.1). If the rubric can't settle "reasonable" without clinical judgment, the spec's scoping condition 3 makes C2 `JUDGMENT`, and acceptance criterion 5 then needs an amendment.
