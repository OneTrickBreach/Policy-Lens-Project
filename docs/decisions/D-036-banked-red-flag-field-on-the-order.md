# D-036: The order carries a red-flag field again, banked and varied like its other lines

- **Status:** Accepted
- **Date:** 2026-11-01
- **Decided by:** Track B (data steward); approved by Track C with three conditions. Track A adds "or the order's red-flag field" to rubric v1's Q18.
- **Supersedes:** D-034's bullet "The red-flag screen line is dropped". The rest of D-034 stands.

## Context
- **Why it was dropped.** D-034 dropped the order's red-flag screen line, on the reading that any red-flag denial refutes every red-flag leaf.
- **What rubric v1 actually says.** Rubric v1 (Q4, Q18) makes a screen refute only the leaf whose items it names, or every leaf when it denies red flags as a whole.
- **What our notes deny.** Fever, bladder and saddle items, but almost never trauma.
- **The result without the line.** 121 C4 and 35 C5 silver dev labels became `NOT_DOCUMENTED`, and the silver mix fell to 66 approve / 23 escalate / 111 records requests. That is the Oct 30 imbalance again.

## Decision
- **The field comes back** as a whole-list denial on the order: "Red flags: none identified on history and exam.", "Screen for serious spinal pathology: negative." and so on.
- **Banked (condition 1).** It is dealt into banks A and B like every other order line.
- **Varied within each bank (condition 1).** Within each bank, half the wordings are built on "red flag" and half aren't, dealt separately, so each bank has both kinds.
- **The same carry (condition 2).** It goes on the same cases as Oct 30–31: 130 of the 280 dev cases, 94 of the 200 silver. The same seeded draw is used (`rf_screen`, 70% of eligible cases).
- **Only where no red flag is planned (condition 3).** That means a case with no red flag whose plan screens for red flags in the notes (RF `NOT_MET`). It never contradicts a note, and a case planned silent stays silent.
- **What it is in the records.** An `RF` span, `REFUTING`, `NONE`, item `RF-screen`. The RF concept status is unchanged.

## Alternatives considered
- **Keep 66/23/111:** honest under rubric v1, but the escalation path would be thin in every partition.
- **Regenerate notes so their denials name trauma:** paid calls, and every note and span would change.

## Consequences
- **Data.** Dev is rebuilt from the committed files with 0 model calls. Only the order document and its spans change, and `order_screened` is back in the generation record. The holdout gets it from the same person-run `order --partition holdout`.
- **Silver (G3).** On tree v1, silver reads the field through its `RF-screen` item, not through `WHOLE_GROUP`, because half the wordings don't say "red flag". Silver isn't rewritten until the freeze.
- **Code-written labels.** C4–C6 on those 94 silver cases again rest partly on code-written text. The B0 report splits them out (D-034), and the banks keep validation's wordings out of dev-test.
