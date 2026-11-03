# D-042: Code, not the NLI model, reads a dated onset against the request date on temporal leaves

- **Status:** Accepted (Nov 2). Track A asked for it on Nov 2, as the rubric steward: "stage 2 will need the request date for C2, in the hypothesis or as a structural date check". Track A reviews this record.
- **Date:** 2026-11-02
- **Decided by:** Track C

## Context
- **The rule.** Rubric v1 (Q9), and Track A's Nov 2 call: a dated onset, coded or narrative, settles C2's four-week rule against the case's request date. An onset under four weeks before the request makes C2 `NOT_MET`. Silver cites the episode's rendered condition ("Condition: Sciatica …" / "Onset: <date>.") as C2's refutation in 62 of 160 train and validation labels.
- **Neither stage could read it.** Until now no prompt or verifier saw the request date.
  - In the Nov 2 pipeline run on 40 silver validation cases (`…-reordered`), extraction cited no onset line for C2, and silver reads 14 of those 40 as `NOT_MET`.
  - Had extraction cited one, DeBERTa would have had to subtract dates it wasn't given.

## Decision
- **Stage 2 (`support-v1`).** On a `TEMPORAL` leaf (C2 in tree v1), a stage-1-verified span is read by code rather than the model when it meets all three conditions:
  - it holds the episode's onset date;
  - that date is 0 to 27 days before `requested_on`;
  - the onset belongs to the episode (`verify/temporal.py`).
- **What the code concludes.** The claim is false, so a `REFUTES` span is `ENTAILED` (score 1.0) and a `SUPPORTS` span is `CONTRADICTED` (score 0.0). The verifier is `onset-date-check@support-v1`. Every other span goes to the NLI model as before.
- **The episode's onset only.** The date must be in the cited text. Two forms count:
  - **Coded:** a rendered FHIR Condition whose `Condition:` line names low back pain, sciatica, lumbar or radicular pain, and the date on its `Onset:` line.
  - **Narrative:** the episode named, then "began", "started" or "onset", and the date, in one sentence.
  - Other conditions' onsets, care start dates and dates in other sentences never count.
- **An older onset settles nothing alone.** Four weeks of care with symptoms still present needs its own quote (call 3), so the code says nothing about an onset of four weeks or more.
- **An onset after the request** is read as a typo, never as recent.
- **Extraction (`extract-v3`)** gets the request date at the top of its prompt, plus one rule: read every date and duration as of that day. That way the model knows to cite an onset line.
- **B0 v2** applies the same check (`onset_refutes`), so the baseline and the pipeline read the rule alike.

## Alternatives considered
- **The request date in the hypothesis** ("As of 2026-10-01, …"): DeBERTa doesn't subtract dates reliably. Card F2 also needs all four candidates to see the same pairs, and a code check works the same whichever of them wins.
- **Leave it to C10.3's fine-tune:** a learned model would still have to learn date arithmetic from a few hundred pairs, and a miss would be invisible.

## Consequences
- **When a coded onset disagrees with the narrative,** the result is `NEEDS_JUDGMENT`, as call 4 asks, with no extra rule. Two accepted quotes of opposite stance on one leaf aggregate to that (`decide/aggregate.py`).
- **Card F2 compares the models** on the pairs the check leaves to them. The check is the same for every candidate.
- **The pipeline's runs before Nov 2** used `support-v0` and `extract-v2`. Their numbers stand as recorded, and the rerun is in `docs/status/C7.3-baseline-gate.md`.
- **The check is code, so a test pins it** (`tests/verify/test_temporal.py`): each date form, the 28-day boundary, another condition's onset, a care start, and a date outside the cited text.
