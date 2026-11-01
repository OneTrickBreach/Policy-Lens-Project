# D-037: Code adds a weakness exam result and an onset citation to the record after the notes; a coded weakness alone is a doubtful red flag in silver

- **Status:** Accepted
- **Date:** 2026-11-01
- **Decided by:** Track B (data steward), on Track A's suggestion. Track A confirmed that the exam line settles C6.

## Context
- **C6 under rubric v1 (Q8).** Weakness counts only when it is bilateral or documented as worsening. A coded "Weakness of muscle of lower limb" with no side, grade or course is a doubtful red flag: `NEEDS_JUDGMENT` (D-021). Our neuro-deficit charts carried only that coded condition and the patient's own report, so every one would go to the nurse.
- **C2 under rubric v1 (Q9).** Symptoms that began under four weeks before the request make C2 `NOT_MET`, citing the symptom duration. The generator recorded no span for it.
- **The schema.** `ManifestCriterion.intended_status` has no `NEEDS_JUDGMENT`, and it is Track C's schema.

## Decision
- **The weakness exam result.** About 70% of neuro-deficit cases, by a seeded draw, get one exam Observation in the rendered record, added by code after the notes. It renders as "Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit." Track A confirmed that line is C6 `MET`.
  - **Always qualifying:** every line documents a worsening course.
  - **The side** is both lower limbs when the notes speak of both legs, so the record never contradicts a note. Otherwise it is left or right, seeded.
  - **The rest stay coded-only,** so the doubtful-red-flag path to the nurse stays tested.
- **The onset citation.** When symptoms began under four weeks before the request, conservative care cites the record's episode condition and its onset line, as one run, `REFUTING`.
- **The doubtful flag in silver.**
  - A red-flag leaf whose flags are all "doubtful" (C6's `neuro_deficit`, in `concept_map.v1.json`) and that has no exam result is silver `NEEDS_JUDGMENT`, with its quotes `NOT_ENTAILED`.
  - The flag is carried beside the manifest, as v0's partial denials were. This adds a third case to the silver derivation rule, beside a contradiction and a `JUDGMENT` leaf. Rubric v1, frozen with tree v1, asks for it.
- **The rendering.** The exam result is a new Observation format with a local code (`urn:policylens:exam`), so no terminology code is invented. Every existing format renders as before, so `RENDERER_VERSION` stays 2 and no document ID changes.

## Alternatives considered
- **Regenerate the neuro-deficit notes with side, grade and course:** paid calls, a new version of every note and span in those cases, and a paid person-run holdout regeneration.
- **Give every neuro-deficit case the exam line:** C6 would never be doubtful in the data, and the nurse path for a doubtful red flag would go untested.
- **Bump `RENDERER_VERSION`:** it goes into every record document's ID, so every record span of every case would move.

## Consequences
- **Dev rebuilt from the committed files (0 model calls).**
  - 6 of the 11 silver neuro-deficit cases have the exam line, and 78 of the 200 silver cases cite their onset.
  - The holdout gets both in its last person-run rebuild.
- **Silver dev on tree v1:** C6 is `MET` on the silver cases with the exam line, and `NEEDS_JUDGMENT` on the 5 coded-only ones.
  - On those 5, C15 is `NEEDS_JUDGMENT` too, unless a treatment plan settles it: a doubtful flag isn't a documented red-flag condition (Q15). Added after the independent review.
- **The side follows the notes.** If a sentence about weakness names a side, the exam line uses it; both sides named gives both legs. Added after the independent review; no dev case changed.
- **Labelers** see the exam line in the chart like any record document. The guide's C6 block quotes it as Track A's example.
- **Code-written evidence.** C6 on those cases rests on code-written text, like the PT summary (D-015), and the B0 report splits it out (D-034).
