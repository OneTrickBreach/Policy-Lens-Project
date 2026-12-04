# Acceptance: the criterion not met (E13.2)

- **Status:** Given to the originator in writing on Dec 4, before the Dec 8 showcase. Merged with all three approving (#81): Track B, Track A (the originator, who takes it as the written statement), and Track C, which wrote it.
- **Why it exists:** the contract's acceptance clause says "the team demonstrates every acceptance criterion in Appendix A, Section 7, or states in writing beforehand which one is not met and why."
- **Counts only.** Which dev cases pass or fail stays out of this statement, and out of the team's chat. The originator picks the showcase's cases on the day, from the dev pool, without seeing them in advance (specification §7), and that pick stays blind.

## Criterion 5: not met in general

**The criterion** (specification §7):

| # | Condition | Behavior | How it is checked |
|---|---|---|---|
| 5 | A case with its conservative-care record removed | `INSUFFICIENT_DOCUMENTATION`, with that criterion in the missing list | Run the case and read the list |

**What PolicyLens does.** The cases are B10.1's copies with the conservative-care record removed (`pt-missing-v1`, D-060), the 8 scored copies whose gold outcome is a records request (run `2026-12-03-pipeline-adversarial`, clean at `3e4dbfe`; D-064). None is approved, so the outcomes are the same with stage 2 advisory, as the showcase runs it (D-064).

| PolicyLens's result | Copies of 8 |
|---|---|
| `INSUFFICIENT_DOCUMENTATION` with C2, conservative care, in the missing list: **criterion 5 met** | 2 |
| `ESCALATE` | 5 |
| `INSUFFICIENT_DOCUMENTATION` without C2 in the list | 1 |

**Why:**
1. **The missing record is usually read as missing.** PolicyLens reads C2 as `NOT_DOCUMENTED` on 6 of the 8 (D-002).
2. **But an escalation comes first.** On 4 of those 6 (the other 2 meet criterion 5), another leaf on the same path comes back `NEEDS_JUDGMENT`: C8, C9, C10 or C12, each `MET` in gold. A path blocked by `NEEDS_JUDGMENT` escalates before the rules ask for records (D-054, rule 4.2 before 4.4). A records request names only what is missing; what is in doubt goes to a nurse.
3. **The doubt comes from the rules that keep an approval off one reading.** Across those 4 escalated copies, those four leaves come back `NEEDS_JUDGMENT` 14 times (3, 3, 4 and 4 a copy):
   - 11 have a supporting quote stage 2 accepted, but fewer than two of the three extraction samples read the leaf `MET`, or a sample's answer for it was unusable or lost a citation at stage 1 (D-054, rules 2 and 3);
   - 1 has only a citation stage 1 rejected (rule 2);
   - 2 have a cited sentence that stage 2 didn't accept (rule 1).

   So the gap is mostly in extraction: the free fast model's samples don't agree, or its quotes fail stage 1 (D-058).
4. **The other 2 copies read C2 itself as `NEEDS_JUDGMENT`,** not missing.
   - One gets a records request naming another path's records instead of conservative care.
   - The other escalates, because a red-flag leaf also needs judgment, and a doubtful red flag always reaches a nurse (D-021).

So the 5 escalations are point 2's 4 and point 4's 1. The 3 records requests are the 2 that meet criterion 5 and point 4's other copy.

**It errs in the safe direction.** None of the 8 is approved, and each goes to a person or gets a records request. On the adversarial pool's 35 scored copies, PolicyLens escalates 28, where gold asks for records on 33, and approves none (D-064).

**At the showcase.** If the originator runs a case with its conservative-care record removed, the likelier result is an escalation, not the records request. The team doesn't choose the case and doesn't know in advance which way it goes. The check is run as written, and its result is recorded as it comes.

**What isn't changed for it.** The decision rules and the pipeline are frozen (`evals/row_freeze.json`, Nov 18), and read 2's pre-registration reads them as frozen. Reordering the rules, or relaxing the two-sample rule, to pass criterion 5 would tune the system on dev-test before read 2. The final report states this limitation (D-064).

## The other nine

The team expects to demonstrate them at the showcase as written. Two depended on work still to land when this was given (Dec 4):
- **Criterion 8** (the final numbers committed after a merged pre-registration): **in place.** Read 2's results are committed (`evals/results/2026-12-04-read-2`, #90). The read ran at `50d5f96`, after its pre-registration merged (#80, `c3d41c4`).
- **Criterion 9** (a stranger reviews a case at the URL): the review page now serves the advisory run with "Decision support only: not approved automatically" (A13.1, #84, redeployed Dec 4). It still needs the deployment warm on the day (`RELEASE_PLAN.md` §5).

If criterion 9's warm replica isn't in place on Dec 8, this statement is updated before the showcase to say so.
