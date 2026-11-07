# What code adds to the record after the notes (G3, D-037)

**Status (Nov 7):** Done (D-037). Every dev case carries both additions.

`policylens/data/notes/record_extras.py` adds two things to a case's record after its notes are written. No model is involved, and the prompts don't change, so cached notes still fit.

## The weakness exam result (rubric v1, Q8)

- **Who gets it.** A patient with the `neuro_deficit` red flag who wins a seeded per-case draw (`exam_draw`, salt `weakness_exam`, `QUALIFY_RATE` 70%). Any other patient gets nothing.
- **What it is.** One FHIR Observation, coded `urn:policylens:exam` `lower-limb-strength` (a local code), dated the request day:
  - **side** (`bodySite.text`): `both lower limbs` when the notes speak of both legs ("both legs", "bilateral", "lower extremities", "legs"), so the record never contradicts a note. Otherwise `left lower limb` or `right lower limb`, seeded;
  - **grade** (`valueQuantity`): 3 or 4 (out of 5), seeded;
  - **course** (`interpretation.text`): always `worse than at the previous visit`.
- **How it renders.** `render.render_resource`, with the same ID scheme as every record document:

  ```
  Muscle strength, left lower limb (exam): 4/5, worse than at the previous visit.
  Date: 2026-03-19.
  ```

  Every existing format renders as before, so `RENDERER_VERSION` stays 2 (`docs/specs/fhir-render.md`).
- **Its span.** The first line, `RF`, `SUPPORTING`, `NONE`, item `RF-exam`.
- **How it is labeled.** Track A confirmed that line is C6 `MET`, `SUPPORTS`/`ENTAILED`. A neuro-deficit case without it keeps only the coded condition, and its C6 is `NEEDS_JUDGMENT` (a doubtful red flag, D-021).

## The onset citation (rubric v1, Q9)

- **When.** When the episode began less than 28 days before the request (`facts.onset`).
- **What.** Conservative care cites the rendered episode condition whose onset line is the episode's: "Condition: Sciatica (SNOMED 23056005).\nOnset: 2026-03-15." The two lines are quoted as one run (rubric v1, rule 2), `CONS`, `REFUTING`, `NONE`, item `CONS-onset`.
- **Another back episode.** A patient whose record also shows an earlier, separate back episode cites the current episode's onset, not the earlier one.
- **Refusals.** A case under four weeks whose conservative care isn't planned `NOT_MET` is an error, and so is a missing onset line.

## Where it runs

- **At generation,** after the order (`generate.generate_case`). The exam document goes after the rendered record and before the notes.
- **In every rebuild** (`order --partition <p>`, and the person-run `--partition holdout`):
  - the old exam document and the old `RF-exam` and `CONS-onset` spans are removed and rebuilt;
  - `check_rebuild` then confirms every other document, span and status is unchanged.
- **Nov 1 dev rebuild:** 6 of the 11 silver neuro-deficit cases got the exam line (3 on one leg, 3 on both), and 78 of the 200 silver cases cite their onset. All checks passed.

## Tests (`tests/data/test_record_extras.py`)

- **The exam result:**
  - about 70% of neuro-deficit cases get it, and no other patient does;
  - it renders as the line Track A confirmed;
  - notes that speak of both legs make it bilateral;
  - `render_resource` refuses a resource it doesn't render.
- **The onset citation:**
  - it cites the current episode's onset lines, which pass stage 1;
  - four weeks or more cite nothing;
  - a mismatch is an error.
- **The rebuild:**
  - the exam document goes after the record;
  - the rebuild is idempotent, and losing the draw removes the line again, with nothing else moving.
- **The committed dev records:** exam results only on neuro-deficit cases, each in the confirmed form, and onset citations only under four weeks.
