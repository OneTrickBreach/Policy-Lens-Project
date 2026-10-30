# PT-missing copies (B10.1, first part)

Acceptance criterion 5 (specification §7): *a case with its conservative-care record removed* gives `INSUFFICIENT_DOCUMENTATION`, with that criterion in the missing list. In the gold and silver pools the rendered record always documents conservative care that happened (`docs/difficulty-taxonomy.md`), so that case has to be built. `policylens/data/pt_missing.py` makes about 10 such copies of dev cases. They are the first part of B10.1's adversarial pool, which later grows to about 40 (PLAN.md §9.4). It runs in Phase 1, right after B6.4 commits the first 20 dev cases.

## Which cases are copied

A source case must be one where removing conservative care, and nothing else, changes the outcome to `INSUFFICIENT_DOCUMENTATION`:
- **The source pool.** It is a **gold** case in the **validation** or **dev-test** partition. It is never a holdout case, and never train, which has no gold labels.
- **The source outcome.** Its outcome, derived from gold by `eval/derive.py`, is `AUTO_APPROVE` through the conservative-care path:
  - no red-flag leaf `MET` or doubtful;
  - every other leaf on that path `MET`.
- **No overlap.** No sentence in its notes holds both conservative-care evidence and another criterion's evidence, so removing one never removes the other. Sources that fail this are skipped, not edited by hand.
- **The draw.** Sources are drawn with a fixed seed from the eligible cases, and the seed and the list are recorded.

## What the copy removes

**All** conservative-care evidence is removed, because conservative care is more than PT. If NSAIDs or home exercise stayed, the criterion could still read `MET`. It is removed from both layers:
- **The rendered record.** The copy drops:
  - the PT referral, the PT visit `Procedure`s, the PT `CarePlan` and its summary line;
  - the NSAID `MedicationRequest`s and their summary line;
  - the home-exercise `CarePlan` activity.

  Every other resource is re-rendered unchanged.
- **Every note.** Each note is split into sentences by a deterministic splitter, and every sentence holding a term from the lexicon below is dropped. No LLM is involved, so the copy is reproducible and costs nothing.

## The copy as a case

- **IDs and pool.**
  - `case_id = "<source case_id>-ptx"`;
  - the same `patient_id`;
  - `pool = "adversarial"`, `split = "dev"`.
- **Partition.** The copy stays in its **source case's partition**: same patient, same partition (experiment cards, "By person").
- **Provenance.** `generator` adds `derived_from` (the source case ID) and `transform` (`pt-missing-v1`).
- **Documents.** Every document is rebuilt with `Document.build`, so its text, hash and ID are new. Every planted span of the source's other criteria is located again in the new text with `Document.span`. The rebuilt manifest must pass `policylens.verify.span.check_manifest`. The conservative-care criterion becomes `intended_status = "NOT_DOCUMENTED"` with nothing planted.
- **Gold labels.**
  - Gold labels for the copy are the source's gold labels, with every span located again and checked with `check_label`. The one change is the conservative-care label, which becomes `NOT_DOCUMENTED` with no evidence.
  - Labels come from people (D-007), so a person reads each copy in full and confirms it before it is committed. That person is recorded as the annotator, and the note says `derived from <source> by pt-missing-v1`.
  - Gold labels for sources exist only from Phase 2 (B7.3). So Phase 1 builds the tool and the copies with their manifests, and the gold labels follow once the sources have them.

## Checks (tests, with `tmp_path` and fixture cases only)

- **No conservative care survives.** The test fails if any PT mention survives in any document of a copy, rendered or written. The lexicon:
  - case-insensitive: `physical therap`, `physiotherap`, `therapist`, `rehab`, `home exercise`, `exercise program`;
  - `\bPT\b`, matched case-sensitively;
  - the NSAID names (ibuprofen, naproxen, meloxicam, celecoxib), `NSAID` and `anti-inflammatory`.

  The lexicon is a versioned constant, and a test checks it catches every PT phrasing in the template catalog.
- **Spans.** Every span in the copy's manifest and gold labels satisfies `text[start:end] == quote` and passes stage 1 in the copy.
- **Nothing else changes.** Every criterion other than conservative care has the same status in the copy as in the source.
- **The outcome.** `eval/derive.py` on the copy's labels gives `INSUFFICIENT_DOCUMENTATION`, and the conservative-care leaf is the only `NOT_DOCUMENTED` leaf blocking the path.
- **Partition and pool.** The copy's partition equals its source's, and its pool is `adversarial`.
- **Holdout.** The tool reads only `data/cases/dev/` (through `policylens.config`). Its tests run on fixture cases in `tmp_path`, and the source list can never name a holdout case.
- **Determinism.** Running it twice gives byte-identical copies.
