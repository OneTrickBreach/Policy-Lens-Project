# D-044: C10 counts a clinical question asking the cause of a red-flag finding

- **Status:** Accepted (Nov 3). Track B and Track C agreed in the group that day, and all three labeled round 2a's C10 under it.
- **Date:** 2026-11-03
- **Decided by:** Track A (policy steward), with Track B and Track C

## Context
- **D-040's line.** A clinical question meets C10 when it names a suspected diagnosis for the MRI to confirm or rule out. One that names no diagnosis is `NOT_DOCUMENTED`.
- **What the orders say.** Some orders for a neurologic red flag ask for the cause of the finding without naming a diagnosis ("Assess the cause of new motor weakness in the leg", raised in Track C's B0 v2 work).
- **Why it matters.** C10 sits under C7, which every path needs. Under D-040's line, such a case with a clearly documented red flag would get a records request instead of approving at once, which the specification promises ("A clearly documented red flag approves at once").

## Decision
- **A clinical question asking the cause of a red-flag finding it names** is a contemplated diagnosis: C10 `MET`.
- **A red-flag finding** is an item of C5's or C6's claim, such as motor weakness, a neurologic deficit, saddle or perineal sensory loss, bladder retention or incontinence, fever or chills, pain at night, or unexplained weight loss.
- **Unchanged from D-040:**
  - a question about the presenting complaint alone (back pain, sciatica, leg numbness) stays `NOT_DOCUMENTED`;
  - so does a question that only characterizes an established diagnosis.

## Alternatives considered
- **Keep D-040's reading and report it as a limitation:** a documented neurologic red flag would then never approve at once when its order asks this way.
- **Reword the generator's questions to name a diagnosis:** the order is part of each case's text, so the gold labels on those cases would be void.

## Consequences
- **Gold:** round 2a's C10 is labeled under this record by all three labelers. Track A re-sealed before the collect.
- **B0 v2** follows it, counting only saddle or perineal numbness as a sensory red-flag finding (`docs/specs/baselines.md`).
- **Silver's C10** follows D-040 and this record (part 2 of Track A's PR #8 review, item 3).
- **Stage 2** reads C10's claim as before. Whether it accepts these quotes is measured, not assumed.
- **The labeling guide** (Track B) mirrors it into §6.
- **Unchanged:** tree v1, its claims and its hash (D-035), the red-flag list, and the contract.
