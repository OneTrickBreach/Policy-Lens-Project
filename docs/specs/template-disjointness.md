# Template disjointness (B8.2)

**Status (Nov 7):** Done. The catalog is final. The person-run holdout check (Nov 1) found 0 exact duplicates and 3 close matches, disclosed in the datasheet.

PLAN.md §9.4 asks that near-miss templates are disjoint between silver dev and silver holdout. C10.3 trains on train-partition silver, so the catalog keeps all four partitions disjoint, which covers that pair too.

## The final catalog

- **The rule.** `policylens/data/notes/templates.py` holds catalog v1: 56 active templates (train 12, validation 12, dev-test 14, holdout 18). Each template belongs to one partition, and each family to one partition (`docs/difficulty-taxonomy.md`).
- **The version and hash.** `CATALOG_VERSION = "v1"` and `CATALOG_SHA256` pin it. The hash covers each template's ID, concept, family, pattern, gold treatment, partition and status. It doesn't cover the predicate, which is code.
- **What the test checks.** A test fails if the catalog changes without the version and the hash being bumped together, in code and in the taxonomy.

## The check on the data: `policylens/data/notes/disjoint.py`

```bash
uv run python -m policylens.data.notes.disjoint dev
POLICYLENS_LLM_OFFLINE=1 uv run python -m policylens.data.notes.disjoint holdout   # a person, own terminal
```

- **The record check** (`record_problems`), for every generation record:
  - every template it names, in a planted span or in its `near_miss` list, is an active catalog template of the record's own partition;
  - every planted near-miss span has a template.
- **Dev.** A test runs the record check on the committed dev records, which shows that no holdout template appears in dev. The `dev` command also prints it.
- **The holdout.** The test can't read holdout records, so a person runs the `holdout` command:
  - it refuses inside Claude Code;
  - it takes its paths from config;
  - it stops if a record names another partition;
  - it prints counts only: records, failed checks, "every template from holdout's catalog: yes/no", and the leak counts below. It never prints a case ID, a template ID or text.
  - **When to run it:** with the holdout rebuild, before `hash-holdout`. Its result goes in the Phase 2 checkpoint.

## Wording leaks (reported)

A model can write a template-like phrase it wasn't asked for. So each template quote planted in a scored partition is compared with every sentence of the notes systems tune on:
- dev-test quotes against train and validation notes (`dev`);
- holdout quotes against all dev notes (`holdout`).

**How matching works:**
- **The match.** The score is the token-set Jaccard between the quote and a note sentence. Notes are split by the PT-missing sentence splitter. The order and the rendered record are written by code, so they aren't scanned.
- **Thresholds.** A score of 0.8 or more is a close match, for a person to judge. Equal text is an exact duplicate. Quotes shorter than 6 tokens are skipped ("No fever." recurs in any chart).
- **Failure.** An exact duplicate makes the command exit 1. On dev, a test fails on one. The `dev` command lists each close match with its text; the holdout command gives counts only.

**Nov 1 result.** 280 dev records, no failed check. Dev-test's 143 template quotes have no exact duplicate and no close match among train and validation note sentences. The closest is 0.77, between two negation templates that say the same thing. No near-miss quote matches any sentence at 0.4 or more.

## Tests

- the catalog's version and hash are pinned, every field but the predicate changes the hash, and the order of templates doesn't;
- the record check passes a record that uses only its own templates, and names each break: another partition's template, one outside the catalog, an inactive one, a near-miss span without a template;
- every committed dev record passes, and no dev-test template quote is written again word for word in train or validation;
- the leak scan finds exact and close matches, skips short quotes, keeps the best match per case, and scans generated notes only;
- the dev report passes clean files and fails on an exact duplicate;
- **the holdout check** (`tmp_path` only):
  - it refuses inside Claude Code;
  - it prints counts only;
  - it fails on another partition's template, and refuses records of another partition;
  - its paths come from config;
- the module names no holdout path.
