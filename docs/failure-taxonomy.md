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

Entries F-002 to F-008 were found on Nov 1–2 by Track C. Their examples come from train cases in the pipeline's five-case run (`evals/results/2026-11-01-pipeline-v1-train5-extract-v2`). Their frequencies are counts on the 40 silver validation cases (`evals/results/2026-11-02-pipeline-v1-validation-silver-reordered`), so no validation text is quoted here.

### F-002: Stage 2 doesn't accept terse record lines
- Found: 2026-11-01, Track C, train and silver validation
- Stage: stage 2
- Example: case lbp-0627d55c4a, criterion C8.signed_order, span "Ordering physician signature: 2026-04-22."
  - Silver reads C8 `MET` on this line.
  - The zero-shot DeBERTa-v3-large gives it P(entailment) 0.00 against "The MRI order is signed and dated by the physician who ordered it."
- Effect: false hold. C8 sits under C7 on every path, so the case can't approve; it escalates.
- Frequency: 141 leaves silver reads `MET` come out `NEEDS_JUDGMENT` with every verified span unaccepted: C8 40, C15 28, C10 27, C9 21, C12 16, C6 4, C2 4, C5 1. Support precision on silver there is 108/171 = 0.63 (C9.1's metric).
- Response: mitigated. C9.3 (Nov 3) found the pinned model disagreeing with people on 43% of gold validation spans. Verifier v1 passed C9.3 at 7.9% on gold validation (D-056). Today stage 2 is advisory because no card F3 candidate was eligible (D-064), not because of C9.3.

### F-003: A denial list doesn't refute the claim for stage 2
- Found: 2026-11-01, Track C, train and silver validation
- Stage: stage 2
- Example: case lbp-086f8321c1, criterion C2.conservative_mgmt, span "Patient denies the use of home stretches, pharmacological agents, or professional physical therapy for this episode." (cited `REFUTES`).
  - Silver reads C2 `NOT_MET` with this span `ENTAILED`.
  - Stage 2 gives it P(contradiction) 0.01, so it's `NOT_ENTAILED`.
- Effect: other. The leaf reads `NEEDS_JUDGMENT` instead of `NOT_MET`. On this path both escalate, but the nurse is shown a refutation nothing accepted.
- Frequency: 30 leaves silver reads `NOT_MET` come out `NEEDS_JUDGMENT` with every verified span unaccepted.
- Response: mitigated. Verifier v1, trained on pairs that include denials, passed C9.3 at 7.9% on gold validation (D-056); stage 2 is advisory because no card F3 candidate was eligible (D-064), not because of C9.3.

### F-004: An irrelevant citation turns "not documented" into "needs judgment"
- Found: 2026-11-02, Track C, train and silver validation
- Stage: aggregation, from span extraction
- Example: case lbp-0627d55c4a, criterion C4.rf_trauma, span "Patient: 72-year-old male." (cited `SUPPORTS`).
  - Stage 2 rejects it, rightly (P 0.00).
  - Aggregation v0 reads a verified span that stage 2 didn't accept as `NEEDS_JUDGMENT` (`decide/aggregate.py`). So C4 is `NEEDS_JUDGMENT` where silver reads `NOT_DOCUMENTED`.
  - On a red flag that is §5 rule 3: the case escalates.
- Effect: false hold. A case that should approve on the other path, or go to a records request, goes to a nurse because of a citation nobody accepted.
- Frequency: 44 leaves silver reads `NOT_DOCUMENTED` come out `NEEDS_JUDGMENT` this way: C4 18, C5 8, C12 7, C9 5, C6 4, C15 2. Thirty are red flags, each enough to escalate its case. All 40 cases escalated in that run.
- Response: kept by design. C10.1's rules (D-054) settle it: a span that passed stage 1 but that stage 2 didn't accept makes the leaf `NEEDS_JUDGMENT`, so a nurse looks rather than the provider being asked for records.
  - v0 chose `NEEDS_JUDGMENT` so that a real near-miss, such as a contradicted span, goes to a nurse rather than to a records request (D-002).
  - This entry is that choice's cost: an off-topic citation does the same.

### F-005: Extraction answers stop before their closing brackets
- Found: 2026-11-01, Track C, train and silver validation
- Stage: span extraction
- Example: case lbp-086f8321c1, one of its three samples. The answer stops with "Expecting ',' delimiter" at character 1,483, so it has no usable span.
- Effect: other. A lost sample lowers self-consistency, and a case that loses every sample escalates on every leaf (the pipeline never reads an unreadable answer as silence, D-002).
- Frequency: 34 of 160 calls on Nov 1, before the retry. 21 of the 30 unreadable answers stopped right after a complete item. With one retry, 11 of 120 samples stayed unreadable in the reordered run.
- Response: one retry with a new seed (2ea5edb). Brackets are never patched on: an answer that stopped early may have lost an item. The free extraction endpoint takes no `response_format` or structured outputs (checked Nov 2), so the JSON is only asked for in the prompt. Still open.

### F-006: An onset date can't be read against the request date
- Found: 2026-11-02, Track C (after Track A's rubric call), train and silver validation
- Stage: retrieval, span extraction and stage 2
- Example: case lbp-086f8321c1, criterion C2.conservative_mgmt, span "Condition: Sciatica (SNOMED 23056005).\nOnset: 2025-12-13."
  - The request is dated 2025-12-24, 11 days later, so silver reads C2 `NOT_MET` (rubric v1, Q9).
  - The extractor, which didn't know the request date, cited the denial line of F-003 and never the onset.
- Effect: other, with a false-approval risk. Here C2 reads `NEEDS_JUDGMENT` instead of `NOT_MET`. Beside a support for four weeks of care, it would read `MET`.
- Frequency: silver cites an onset for C2 in 48 of 120 train cases and 14 of 40 validation cases. On those 14 validation cases:
  - the extract-v2 pipeline cited none;
  - retrieval put the record in C2's top 5 in none;
  - the extractor still cited none with the request date in its prompt (`extract-v3`), and none again with the record added to C2's passages (pipeline-v1).
- Response: fixed by D-043 (Nov 2–3), in three parts:
  - stage 2's onset check reads a cited episode onset under four weeks before the request as refuting C2;
  - `extract-v3` gives the model the request date;
  - pipeline-v2 has code cite each such record against C2, since the extractor won't.

  Checked on train, the check reads all 48 of silver's onset citations as recent and fires on no other train case. On the 40 silver validation cases it fires in exactly the 14 (`2026-11-03-pipeline-v1-validation-silver-onset-cited`): C2 reads `NOT_MET` in all 14, and C2's silver spans recalled went from 37/79 to 51/79.

### F-007: The trauma red flag (C4) is never cited
- Found: 2026-11-01, Track C, train and silver validation
- Stage: span extraction, with retrieval
- Example: case lbp-0a77348bed, criterion C4.rf_trauma.
  - Silver's span is "Screen for serious spinal pathology: negative." (`REFUTES`: rubric v1 reads a screen as refuting the red flags it covers).
  - The extractor cited "Patient: 77-year-old male." instead, which stage 2 rejected. So C4 reads `NEEDS_JUDGMENT` and the case escalates (F-004).
- Effect: false hold
- Frequency: 0 of C4's 19 silver spans recalled. Retrieval puts 0.52 of them in front of the extractor at k=5 (F-001). Of the 44 items the model wrote with no quote and no stance, 18 were on C4.
- Response: open. It is an extraction miss: verifier v1 passed C9.3 at 7.9% on gold validation (D-056), but it can't cite a line the extractor skips. A prompt change remains, together with F-004 (D-054).

### F-008: Stage 2 accepts an off-topic denial as a red-flag refutation
- Found: 2026-11-02, Track C, train and silver validation
- Stage: stage 2
- Example: case lbp-0e37166f25, criterion C5.rf_cancer_infection, span "Patient denies the use of analgesics, physical therapy, or home stretching routines for this episode." (cited `REFUTES`).
  - Stage 2 accepted it, with P(contradiction) 0.83.
  - Silver reads C5 `NOT_DOCUMENTED`: the line says nothing about cancer or infection.
- Effect: misread citation. A reviewer is shown a refutation of the cancer and infection red flag that doesn't refute it, and C5 reads `NOT_MET` instead of `NOT_DOCUMENTED`.
- Frequency: 41 accepted spans have no silver span of their stance on their criterion: C13 14 (a judgment leaf, so they change nothing), C5 7, C9 7, C6 6, C2 5 and C4 1, all refutations, and C10 1 support. Refuting-citation precision on silver is 66/117 = 0.56 (C9.1's metric).
- Second form (C11.1 error analysis, 2026-12-04, Tracks B and C): stage 2 also accepts a neutral statement with no denial at all as a red-flag refutation, and negated urinary or physical-therapy items as evidence for C5.
- Frequency of both forms in the C11.1 tagging: 12 / 73 NEW row-errors on dev-test (deep 0, foundation 7, classical 2, baseline 3)
- Related: F-004 starts from the same root (the extractor cites the wrong sentence), but there stage 2 rejects the citation and aggregation still makes the criterion NEEDS_JUDGMENT; here stage 2 accepts it
- Response: open. Verifier v1 passed C9.3 at 7.9% on gold validation (D-056); stage 2 is advisory because no card F3 candidate was eligible (D-064), not because of C9.3, so a wrong refutation can force an escalation, never an approval.

### F-009: Exam planned silent on a neurological red-flag case
- Renumbered from Track B's F-001 on Nov 2, when it met Track C's F-001 in the merge, and again to F-009 on Nov 3, when it met Track C's F-002 to F-008; found first, numbered last.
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

### F-010: Approvable cases escalate, because one sample cites a documentation leaf and two don't
- Found: 2026-11-14, Track C, validation (silver and gold pools), with C10.3's verifier in gate mode (C10.2, D-055).
- Stage: span extraction (the samples), read through aggregation's 2-of-3 rule (D-054).
- Example: case lbp-5a92bbedb2 (gold validation, approvable by its labels), criterion C9.findings_documented.
  - The span is "Neurological exam shows normal strength, sensation, and reflexes in the bilateral lower extremities, but the straight-le…", which passes both stages.
  - The three samples read C9 `NOT_DOCUMENTED`, `MET` and `NOT_DOCUMENTED`, so C9 is `NEEDS_JUDGMENT` and the case escalates.
- Effect: false hold. The case goes to a nurse when its labels approve it.
- Frequency:
  - 24 of the 25 validation cases the labels approve don't approve in gate mode.
  - Of the 85 gold-`MET` leaves of those cases that the pipeline reads `NEEDS_JUDGMENT`, 48 are "the union reads `MET`, but only one sample does". 23 more are spans stage 2 didn't accept.
  - Most are C9 and C10, then C12 and C8.
  - Setting the rule to 1 reading would add 1 silver approval and no gold one, because a case has several such leaves.
- Response: open. This is the binding limit on coverage now that stage 2 agrees with people (D-056). It is a measurement for C11.1 and card F3: the extraction prompt, or per-leaf retrieval of the documentation leaves.

### F-011: The "no plan is made" trap passes stage 2 (near-miss support)
- Found: 2026-12-01, Track B (B11.1 stratified tables), dev-test
- Stage: stage 2
- Example: case lbp-b41cf773a7, criterion C15, span "He questioned if surgical intervention might be beneficial at this stage."
- Effect: misread citation (a false approval if auto-approval were on)
- Frequency: the deployed verifier (s20261030) catches 3 / 13 F-NOPLAN traps on dev-test, against 22 / 22 in every other family; median deep seed 4 / 13, foundation (judge) 0 / 13; baseline and classical 13 / 13
- Response: open, and disclosed. At the deployed seed every miss is an F-NOPLAN trap (it catches 22 / 22 elsewhere), so the trap explains all of that seed's age and sex gaps. At the median seed it explains most of them: 6 of 10 under-65 traps are F-NOPLAN, against 7 of 25 at 65+, and 10 of 21 female near-misses, against 3 of 14 male
- Mechanism (C11.1 error analysis, 2026-12-04, Tracks B and C): all 26 of the NEW row-errors tagged as a plan read from a patient's question are this trap (NM-TX-01): 22 are the planted near-miss accepted on C15 (deep 9, foundation 13), and 4 are the same planted sentence cited on C10 (deep 2, foundation 1, classical 1). The trap fools the verifiers on C10 too, not only on the leaf it was planted on

### F-012: Silver labels disagree with the generated text (silver label error)
- Found: 2026-11-12, Track B, 80 silver train cases (dev)
- Stage: data/generator
- Example: case lbp-1f518ae5aa, criterion C15, span "He reports saddle anesthesia and urinary retention."
- Effect: other (wrong silver label)
- Frequency: 136 / 800 audited labels wrong (17%); 0 / 80 case outcomes changed (Wilson upper 0.046)
- Response: fixed in part. Rules V1, V2, V4, V5, V6a, V7 and the C5 review-of-systems rule addressed 127 of 136; 356 dev labels changed (17 statuses, 0 outcomes); holdout silver re-frozen (D-053)

### F-013: The free extractor misses evidence
- Found: 2026-11-02, Track C, silver validation (0.491 after D-039); gold validation 0.450 from Nov 9; gold dev-test 0.533 from Nov 23 (C11.1); confirmed at read 2
- Stage: span extraction
- Example: case lbp-0d4de045da, criterion C2, gold span "The patient returns for evaluation of acute sciatica that began three weeks ago." not extracted
- Effect: false hold
- Frequency: the extractor's evidence recall, not the verifier's: 0.533 on dev-test gold; at read 2, 0.550 gold and 0.512 silver, while retrieval recall is 0.868 and 0.901, so most of the loss is at extraction
- Response: open: the extractor is the free model D-058 names; a fix would be per-leaf retrieval or another model. It starts after F-001's reranker fix (D-039), whose 0.40 to 0.49 step F-001's Response records

### F-014: Two draws of the same prompts disagree
- Found: 2026-12-02, Track A (A12.1), validation silver
- Stage: span extraction
- Example: case lbp-1c8380f343, criterion C9, status MET in one draw and NOT_DOCUMENTED in the other
- Effect: other (unstable statuses and approvals)
- Frequency: 97 / 400 statuses and 4 / 40 outcomes differ between two same-night draws; reordered sections 123 / 400, a hint above the noise, not a finding
- Response: reported as the noise floor (D-063); a read is one draw

### F-015: A case with its care record removed escalates instead of asking for records
- Found: 2026-12-03, Track C (C12.1, card F3 on the B10.1 pool), adversarial dev-test copies
- Stage: span extraction, read through aggregation
- Example: copy lbp-19541f3e58 of source lbp-a72917d90a, criterion C2
- Effect: other (escalation instead of a records request, the safe direction)
- Frequency: criterion 5 met on 2 / 8 scored T1 copies
- Response: open; stated in writing before the showcase (docs/acceptance.md, #81)

### F-016: Evidence or negation from another criterion is misapplied to the target criterion
- Found: 2026-12-04, Tracks B and C (C11.1 error analysis, cards F2 and F3 field 9), dev-test
- Stage: stage 2
- Example: case lbp-074d3037b7, criterion C13, span "No prior lumbar spine imaging."
  - C13 is a judgment leaf, so this example changes no outcome; on an automatable leaf the same mechanism changes outcomes (see F-008's Frequency line).
- Effect: misread citation
- Frequency: 19 / 73 NEW row-errors on dev-test (deep 1, foundation 6, classical 7, baseline 5)
- Response: open

### F-017: Benign or unconfirmed near-miss symptom/history is accepted as a red flag
- Found: 2026-12-04, Tracks B and C (C11.1 error analysis, cards F2 and F3 field 9), dev-test
- Stage: stage 2
- Example: case lbp-56f8f30d30, criterion C5, span "Patient reports nocturnal cramping in the calves likely due to inadequate hydration."
- Effect: misread citation
- Frequency: 6 / 73 NEW row-errors on dev-test (deep 4, foundation 1, classical 1, baseline 0)
- Response: open

### F-018: Partial or unconfirmed clinical record line is accepted as meeting full criterion
- Found: 2026-12-04, Tracks B and C (C11.1 error analysis, cards F2 and F3 field 9), dev-test
- Stage: stage 2
- Example: case lbp-091ee7665e, criterion C6, span "she reports saddle anesthesia and urinary retention."
- Effect: misread citation
- Frequency: 3 / 73 NEW row-errors on dev-test (deep 0, foundation 2, classical 0, baseline 1)
- Response: open

### F-019: Other one-off NEW mechanism errors across individual criteria
- Found: 2026-12-04, Tracks B and C (C11.1 error analysis, cards F2 and F3 field 9), dev-test
- Stage: stage 2
- Example: case lbp-324e357750, criterion C9, span "Working diagnosis: sciatica."
- Effect: other (mixed)
- Frequency: 7 / 73 NEW row-errors on dev-test (deep 1, foundation 0, classical 2, baseline 4)
- Response: open
