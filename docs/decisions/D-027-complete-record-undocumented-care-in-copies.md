# D-027: Every case carries its complete rendered record; undocumented conservative care exists only in PT-missing copies

- **Status:** Accepted
- **Date:** 2026-10-30
- **Decided by:** Devadarshini Pazhanivel Thenmozhi (Track B, data steward), with Ishan Biswas (Track C)

## Context
- **Every resource is rendered.** Each case includes its Synthea record rendered as text (D-015). The record always documents conservative care that happened: PT visits, the care plan, NSAID orders.
- **So injections can't hide it.** The difficulty taxonomy's "not documented" and vague-duration injections can't make conservative care undocumented in the main pools.
- **Withholding was considered and rejected.** One fix was to leave a case's rendered resources out, per criterion. That had three problems:
  - it would have put the withheld list in `PARequest.generator`, which the system under test reads;
  - it would have removed evidence for other criteria;
  - it contradicts the signed specification (§3, "Known gaps": "every patient has one complete record").

## Decision
- **No withholding.** Every case in the gold and silver pools carries every rendered resource of its episode.
- **What "not documented" covers.** In the gold and silver pools it applies only to facts no resource carries: exam findings, plans discussed only in notes, signatures, red-flag screens, and facts that never happened and go unmentioned.
- **Absent conservative care is always stated.** A patient with no conservative care in the record always has a note saying so, which makes it `NOT_MET`, never `NOT_DOCUMENTED`.
- **Undocumented conservative care** exists only in about 10 PT-missing copies of dev-test cases, gold first, then silver cases that a person labels in full (B10.1, `docs/specs/pt-missing-copies.md`). These remove conservative care from both the record and the notes, and stay in their source case's partition. They cover acceptance criterion 5.
- **Two companion rules (Track C's requests):**
  - the renderer writes each PT course as one summary line, with session count, dates and duration in weeks (B6.2);
  - every near-miss template names a required record state, and the generator refuses to plant it on a case whose record contradicts it (B6.3).

## Alternatives considered
- **Per-case withholding, with the list moved into `InjectionManifest`:** more realistic charts, but it needs a schema PR and a signed amendment to the specification's "Known gaps", and it was slower to land.
- **A uniform chart that never renders PT or NSAID resources:** nothing leaks, but structured conservative-care evidence (the reason for D-015) is lost, and it bends "one complete record".

## Consequences
- **Targets.** The "not documented" share drops to 15% (`docs/difficulty-taxonomy.md`).
- **Vague durations** in notes can always be resolved from the record, so `VAGUE_DURATION` tests "use the record, not the note".
- **The contract is unchanged.** "Known gaps" stays true.
- **The datasheet** (B12.1) says that undocumented conservative care appears only in the adversarial pool.
