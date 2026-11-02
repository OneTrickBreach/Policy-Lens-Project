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

### F-001: The reranker's cut drops red-flag lines
- Found: 2026-11-01, Track C, train and silver validation (the C8.4 ablation). The example is a train case.
- Stage: retrieval
- Example: case lbp-086f8321c1, criterion C6.rf_neurologic, span "He reports urinary retention and saddle anesthesia."
  - Fusion (RRF of BM25 and BGE-M3) ranks the note chunk holding it 1st for C6. bge-reranker-v2-m3, cutting fusion's top 20 to 5, ranks it 10th, so the extractor never reads it. The record "Condition: Retention of urine" falls from 5th to 6th.
  - The reranker's top two are "Patient: 70-year-old male." and the saddle-numbness record; a pain score is 3rd. It prefers short structured records to the note sentence that states the red flag.
  - In this case one of the three silver supports (the saddle-numbness record) survives the cut.
- Effect: false hold. A present red flag the extractor never sees reads `NOT_DOCUMENTED`, so the red-flag path (C3) can't approve. The case falls to the conservative-care path (C2 and C15). There, a patient days into a cauda equina picture can come out `INSUFFICIENT_DOCUMENTATION`, a records request, which is what D-021 is there to prevent.
- Frequency: silver spans in fusion's top 5, then after the reranker's cut, on 120 train and 40 silver validation cases:
  - C6 262/280 → 129/280;
  - C4 42/81 → 6/81;
  - C15 189/267 → 114/267;
  - C5 126/182 → 101/182.

  Only C2 gains, 258/321 → 266/321 (`evals/results/2026-11-02-retrieval-ablation-v1-silver-train-validation-ordered`).
- Response: fixed in the pipeline by D-039 (accepted Nov 2). The reranker now orders fusion's top 5 instead of cutting fusion's top 20 (`hybrid_reordered`), so C6's recall@5 is back to 0.94. On the pipeline, silver spans recalled on silver validation went from 0.40 to 0.49. Still open:
  - C4, at 0.52 at k=5 and 0.73 at k=7;
  - the reranker's preference for short records, which still sets the order the extractor reads.

### F-002: Exam planned silent on a neurological red-flag case
- Renumbered from Track B's F-001 on Nov 2, when it met Track C's F-001 in the merge; found first, numbered second.
- Found: 2026-10-30, Track B, while reading the validation generation run (dev).
- Stage: data/generator.
- Example: case `lbp-1caa114e56` (silver), concept `EXAM` (exam findings documented). The planner made the exam silent, so its silver status is `NOT_DOCUMENTED`. The case's red flag is a neurological deficit ("Condition: Weakness of muscle of lower limb"), and the visit note says "Sciatica with associated lower extremity weakness." in its assessment.
- Effect: other (a silver label a person may read differently). A labeler could take the stated weakness as a documented clinical finding and mark the exam criterion `MET`. Then a system that agrees with the labeler is scored as wrong on silver.
- Frequency:
  - 1 / 80 validation cases ship like this.
  - 1 more slot (`lbp-2921fedea5`) had the same plan. The silence check refused all 4 of its attempts on "neurological deficits", and a spare took its place: 1 of the 3 rejected slots in the run.
- Response: fixed in silver.
  - **Track A's C9 answer** (Oct 30): a deficit counts when a clinician states it as a finding or assessment. Track A agreed that a coded condition is such a statement.
  - **Silver's `stated_deficit` rule** reads the record's coded condition ("Condition: Weakness of muscle of lower limb") as that statement. So the case's C9 silver label is `MET`, citing that line. It affects 5 dev cases (3 train, 1 validation, 1 dev-test).
  - **The planner is unchanged**, so dev and holdout keep the same plan distribution.
  - **The silver audit (B8.1)** still includes these cases.
