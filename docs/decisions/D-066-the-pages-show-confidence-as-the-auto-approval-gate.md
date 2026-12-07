# D-066: The review pages show structural confidence as the auto-approval gate (A13.2)

- **Status:** Proposed (Dec 7), by Track A (A13.2). The instructor agreed to the UI change for the showcase.
- **Date:** 2026-12-07
- **Decided by:** Track A, with Track C's review

## Context
- **What the score is.** Structural confidence (D-005, confidence v1, D-055) is the weakest of four parts, and 0 when check 1 dropped a quote on the decision's path in any extraction reading. Its one use is rule 5: a would-be approval below its verifier's recorded threshold (0.3161 for verifier v1) escalates.
- **What it does now.** Stage 2 is advisory and auto-approval is off (D-064), so rule 5 changes no outcome (D-055, "Consequences").
- **What the pages showed.** A bare "Structural confidence 0.00" on the index. On the served runs that is:
  - 46 of 80 dev-test cases and 19 of 40 validation cases;
  - all but one of them because check 1 dropped a quote in an extraction reading.
- **How it reads.** To a nurse or a classmate, "confidence 0.00" says the evidence is wrong. In fact every quote shown passed check 1, and the score only says that the case couldn't approve on its own.
- **What the contract asks.** The specification lists "a structural confidence score from criterion types, retrieval agreement, agreement across three extraction samples and stage-2 scores" in the output. Its "When wrong" paragraph describes this use: approval needs "confidence above a threshold set on dev data".

## Decision
The pages show the score as what it does: the auto-approval gate. The Decision, `GET /cases` and the PAS response don't change.
- **Case page, advisory:** "Auto-approval gate: 0.46, off", and that auto-approval is off (D-064), so it decides nothing here.
- **Case page, gated:** the score against its verifier's recorded threshold (`thresholds.threshold_for`): "clears 0.32" or "below 0.32", with "below it, a nurse decides". A verifier with no recorded threshold shows the score alone.
- **A 0 says why,** from its parts:
  - "check 1 dropped a quote on the decision's path" (and "every quote shown passed check 1" when that holds);
  - or the part at 0, such as self-consistency.
- **The structural confidence and its parts stay on the page,** under the gate, by that name, with "a gate, not a probability".
- **The index:**
  - the column is "Auto-approval gate", with cells such as "0.00 · off · check 1 dropped a quote" and "0.46 · clears 0.32";
  - one line above the table says what the gate is.

## Alternatives considered
- **Leave it as it was.** The page was right, but a bare 0.00 on most rows invites the wrong reading, and the page didn't explain it until the case was opened.
- **Remove the score from the pages.** The contract lists it in the output, and dropping it would look like hiding a weakness.
- **"Approval readiness".** It reads as a judgment on the case itself. A case that deserves approval can score 0.
- **"Auto-approval check".** It is confused with check 1 and check 2, which the same page shows.
- **"Blocked" or "clears" on every run.** On an advisory run, "clears" would suggest the case could approve. There the gate is "off".
- **A hard-coded threshold.** Thresholds are recorded per verifier (D-055), so the page reads the decision's own.

## Consequences
- **Code:**
  - `policylens/api/report.py` (the banner, `index_page`, `gate_state`) and `tests/api/test_report.py`;
  - `docs/specs/review-report.md`;
  - `decide/confidence.py` and `decide/thresholds.py`, frozen with card F3's PolicyLens row, aren't touched.
- **No decision, metric or logged run changes.** Metric impact: none.
- **The showcase.**
  - The demo runs from the commit tagged `week13-demo`, so the tag moves to this change's merge.
  - The demo videos are recorded again on it.
  - The hosted copy is redeployed (Track C).
- **The rollback's gated page** (`2026-11-25-stage2-ablation-validation-silver-gate`) now shows its one approval as "clears 0.32", the same case on the advisory run as "off", and the rest of the gated run as "clears" or "below".
