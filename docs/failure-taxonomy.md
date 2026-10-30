# Failure taxonomy

A living log of how PolicyLens fails, **appended weekly** rather than written at the end (PLAN.md §17). Target: at least 8 entries by Week 9.

Each entry needs a real example (a case ID and span), the stage where the failure starts, and what we did about it. A failure we found and could not fix is still an entry.

## Entry format

```
### F-NNN: Short name
- Found: YYYY-MM-DD, by whom, on which split (dev only; never holdout outside the scheduled reads)
- Stage: retrieval | span extraction | stage 1 | stage 2 | aggregation | data/generator
- Example: case <id>, criterion <id>, span "<quote>"
- Effect: false approval | false hold | misread citation | wrong-patient citation | other
- Frequency: n / N on <split>
- Response: fix, mitigation, or "open"
```

## Expected failure families

These come from the plan and literature. Each one becomes an entry once we observe it.

- Negation misread ("denies radiculopathy" read as radiculopathy present)
- Vague or partial duration counted as complete ("started PT", "referred to PT in March")
- Near-miss support that passes stage 2
- Note contradicts the structured record
- Evidence buried in copied-forward text
- Criterion not documented, but care happened (fragmented care, terse notes)
- Offset drift after a text transform
- Generator text disagrees with its own manifest (silver label error)

## Entries

### F-001: Exam planned silent on a neurological red-flag case
- Found: 2026-10-30, Track B, while reading the validation generation run (dev).
- Stage: data/generator.
- Example: case `lbp-1caa114e56` (silver), concept `EXAM` (exam findings documented). The planner made the exam silent, so its silver status is `NOT_DOCUMENTED`. The case's red flag is a neurological deficit ("Condition: Weakness of muscle of lower limb"), and the visit note says "Sciatica with associated lower extremity weakness." in its assessment.
- Effect: other (a silver label a person may read differently). A labeler could take the stated weakness as a documented clinical finding and mark the exam criterion `MET`. Then a system that agrees with the labeler is scored as wrong on silver.
- Frequency:
  - 1 / 80 validation cases ship like this.
  - 1 more slot (`lbp-2921fedea5`) had the same plan. The silence check refused all 4 of its attempts on "neurological deficits", and a spare took its place: 1 of the 3 rejected slots in the run.
- Response: open. Three things are needed:
  1. **The rubric (A7.1)** settles whether a stated deficit, without an exam, documents the exam criterion.
  2. **The planner** makes exam silence ineligible on `neuro_deficit` red-flag cases at the next regeneration. Changing it mid-run would re-plan partitions already generated.
  3. **The silver audit (B8.1)** includes this case.
