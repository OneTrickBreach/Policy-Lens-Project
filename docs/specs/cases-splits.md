# Splits and case assembly (B6.4)

## Splits: `policylens/data/splits.py`

Every patient is assigned a **partition** and a **pool** by a seeded draw. The draw happens once, after Synthea runs and before any note is generated or read (PLAN.md §9.4; experiment cards, "Partitions").

| Partition | Gold | Silver | Total needed |
|---|---|---|---|
| train | 0 | 120 | 120 |
| validation | 40 | 40 | 80 |
| dev-test | 40 | 40 | 80 |
| holdout | 40 | 200 | 240 |

- **Patient-level.** The unit is the patient. Each patient has one case now, and a PT-missing copy (B10.1) inherits its source's partition.
- **Stratified by red-flag branch.** Within each branch, patients are shuffled with the seed. Each branch is then dealt to the partitions in proportion to their totals, by largest remainder, so every partition gets about the cohort's 20% red-flag share. That's at least 12 red-flag patients in dev-test (F3, `docs/difficulty-taxonomy.md`).
- **Spares.** The cohort (600) exceeds what's needed (520), so each partition gets its share of the remainder as `spare` silver cases. A gold case whose generation is rejected is replaced by the partition's next spare, never by a patient from another partition.
- **Order.** Within a partition, patients keep their shuffled order. Gold slots come first, then silver, then spares, each stratified by branch. So "the first 20 validation cases" is a fixed, seeded list.
- **Case IDs** are opaque: `lbp-` plus the first 10 hex characters of the SHA-256 of `"<seed>:<patient_id>"`. Nothing in an ID says partition, pool or difficulty.
- **The record.** `data/splits/assignment.v1.json` (committed) holds, for each patient: patient ID, case ID, partition, pool and order. It also holds the seed, the facts file's SHA-256 and the counts. It contains no case text and no labels.
- **No branch in the record.** The red-flag branch used for stratifying is **not** committed: it predicts the RF, CONS and TX statuses of holdout cases (D-008; Phase 1 review). It was removed from the branch's history on Oct 30. It stayed visible through PR #1, which is disclosed in D-028. It stays in the git-ignored `data/synthea/output/facts.jsonl`, which holds every patient's facts, holdout included. Treat that file like the holdout: never read it for analysis.

  Committing it before any case exists is what shows the assignment came first. *(The partition's location was proposed to Track C in the Phase 1 plan; the runner reads partitions from this file.)*

## Case assembly: `policylens/data/cases.py`

A case is one `PARequest`:
- **Basic fields:**
  - `case_id` from the assignment;
  - `patient_id` (Synthea's ID);
  - `pool` (gold or silver; adversarial for B10.1 copies);
  - `split` (`holdout` for the holdout partition, `dev` for the others);
  - `procedure = "lumbar_spine_mri"`;
  - `requested_on` = the MRI order's date.
- **Documents:**
  - the rendered record (`policylens.fhir.render`, as of `requested_on`);
  - the generated notes (B6.3), as `note` documents.
- **Generator:** `generator = {"model", "prompt_version", "seed", "renderer_version"}`. Nothing in it describes planted difficulty.
- **Where cases go.**
  - Dev cases go to `data/cases/dev/<partition>.jsonl`, one JSON object per line, sorted by case ID.
  - Holdout cases are written only by a generation run a person starts outside Claude Code, to the guarded path from `policylens.config`: `holdout.jsonl` in the holdout case directory (`write_holdout_cases`, D-031). Tests use `tmp_path` only.
  - **Before the freeze, only hashes are committed.** `uv run python -m policylens.data.cases hash-holdout` writes `data/splits/holdout_hashes.v1.json`, the SHA-256 of the holdout cases and generation records, and of what is derived from them: the holdout manifests and `silver_holdout.jsonl` (Nov 1). It refuses until all four exist, so it runs after the holdout silver labels. A person runs it in their own terminal, and it refuses inside Claude Code (D-031).
  - **At the freeze (B9.3),** `freeze-holdout` checks every file against the record and stamps `frozen_on` in it, once. The person then commits the four files themselves with the record (D-031). From then on `hash-holdout` is append-only: every recorded file must still match, and the only file it may add is the sealed gold labels (D-048, `docs/specs/holdout-labels.md`).
- **Checks before writing:**
  - every case validates as a `PARequest`;
  - every document belongs to the case;
  - text is NFC with LF line endings;
  - the case's partition matches the assignment.
