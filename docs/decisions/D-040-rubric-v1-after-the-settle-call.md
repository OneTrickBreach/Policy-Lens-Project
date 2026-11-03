# D-040: Rubric v1 after gold round 1's settle call: C10, C15 and C2

- **Status:** Accepted (Nov 2). Track B and Track C agreed in the group that day.
- **Date:** 2026-11-02
- **Decided by:** Track A (policy steward), with Track B and Track C

## Context
- **Round 1 split on three leaves.** At the settle call, the labelers' disagreements on C10, C15 and C2 came from readings rubric v1 left open. The few others, on C4, C5 and C12, the rubric already settles, so they needed adjudication only.
- **C10 is needed on every path.** It sits under C7, which the root requires whatever the indication. So how strictly C10 reads decides whether a red-flag case can approve at all.
- **Stage 2 doesn't see the request date** (D-009): it reads a claim and a quote. So it can't measure an onset date against the request.

## Decision
`rubric.v1.md` gets three rules, marked "(Nov 2)", plus the C6 exam-line example the guide's §6 already carries:
1. **C10:** a clinical question naming a suspected diagnosis, for the MRI to confirm or rule out, is the LCD's "contemplated diagnosis … derived from the MRI findings": `MET`. A question naming no diagnosis, or asking only to characterize one already established, is `NOT_DOCUMENTED`.
2. **C15:** the patient declining surgery and injections, or preferring to avoid them, is `NOT_MET`, as PC-07's example already is. It isn't the recorded interest of Q13.
3. **C2:**
   - Q2 holds: one quote, or one run of consecutive sentences (Q17), must show both the care and the still-present symptoms. In separate quotes, they're `NOT_DOCUMENTED`.
   - A dated onset, coded or written out, less than four weeks before the request date is `NOT_MET` (Q9). Exactly four weeks is enough, and an older onset settles nothing on its own. An onset that disagrees with the narrative is `NEEDS_JUDGMENT` (rule 5).

## Alternatives considered
- **C10, only a treatment decision counts:** a cauda equina or metastasis order without a stated plan would ask for records instead of approving, against the contract's "a clearly documented red flag approves at once" (F3). The broader reading keeps disc cases safe, because C15 still gates them.
- **C15, a refusal is `NOT_DOCUMENTED`:** a refusal says nothing is under consideration, and PC-07 already labels one `NOT_MET`.
- **C2, a care quote and a symptoms quote add up:** Q2 is Decided, and the pipeline verifies quote by quote.

## Consequences
- **Gold labels:** each labeler relabels C2, C10 and C15 and seals again, and Track B collects again (B7.2). D-042 (Track B) splits this: round 2a, on the shared and validation cases, starts once this merges; round 2b, on the dev-test singles, waits for the row freeze.
- **The labeling guide** (Track B): §6 takes this text. §5.6's Q13 and C15 lines and §5.2's partial-denial text are brought in line, and §6 wins over §5 wherever they differ.
- **Silver and B0:** silver's rules and B0 v1's C10 and C2 rules follow these readings (Track B, Track C).
- **The pipeline:** Track C checks a dated onset against the request date in code, under its own decision record. The verifier and the judge read the same pairs as before.
- **Unchanged:** tree v1, its claims and its hash (D-035), the red-flag list, and the contract.
