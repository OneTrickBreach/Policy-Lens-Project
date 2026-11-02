# Labeling batches (B7.3)

`policylens/labels/batches.py` decides which gold dev cases each person labels, exports their sheets, and reports progress toward the 60 (PLAN.md §9.5, B7.3). It never shows or suggests a label.

```bash
uv run python -m policylens.labels.batches plan --annotators <h1> <h2> <h3> [--unblinded <h> ...]
uv run python -m policylens.labels.batches export --tree <tree.json> [--annotator <h>] --out .cache/labeling/round1
uv run python -m policylens.labels.batches status --tree <tree.json> --labels data/gold/dev.jsonl
```

## The plan: `data/splits/labeling_batches.v1.json`

- **Order.** Gold cases are taken in their slot's assignment order. A spare that replaced a gold slot takes that slot's place (from the generation record's `replaces`). That order is the seeded draw of B6.4, so the batches need no new random draw.
- **Shared, 30.** The first 30 gold cases of `validation` (labeling guide §7). All three annotators label them.
- **Single, 30.** The next 30 gold cases: validation's remaining 10, then dev-test's in order. Each annotator gets 10:
  - validation's are dealt round-robin to the blind annotators, meaning everyone not named in `--unblinded`;
  - dev-test's then fill each annotator up to 10, round-robin.

  An unblinded annotator (D-033) therefore labels no validation single. With nobody unblinded, all three share both kinds.
- **Oct 31 plan:** `--annotators deva teja ishan --unblinded ishan`. It gives 30 shared validation cases; deva and teja get 5 validation and 5 dev-test singles each, and ishan 10 dev-test singles.
- **The plan is refused when:**
  - fewer than 60 gold dev cases exist;
  - the annotators aren't exactly 3 distinct short handles (lowercase letters, digits or `-`, at most 12 characters; never names, guide §1);
  - a plan file already exists. It is replaced only with `--replace`, because labels may already point at it;
  - an unblinded handle isn't an annotator, or the validation singles don't fit the blind annotators' quota.
- **Contents.** The file holds only case IDs, the handles, the unblinded handles with their reason (`D-033`) and the rule used. Nothing in it describes a case's content, pool make-up or difficulty.

## Export

- **Each person exports their own sheets** on their own machine, with `--annotator <their handle>`. The export reads only committed files (the dev cases, the plan and the frozen tree), and it is deterministic: on Nov 1 an `--annotator teja` export (Track A's handle) matched the same folder of the earlier all-annotator export byte for byte. So no case text is sent between people.
- **One folder per annotator** with their shared and single cases, written by `labels/sheets.py`, so they are blind exactly as that tool is.
- **When.** After tree v1 is frozen, with `--tree data/criteria/criteria_tree.v1.json`, because labels name the tree's leaves. A test export with tree v0 on Oct 31 wrote 40 cases per annotator, and was deleted.
- **Default output** goes under `.cache/labeling/`, which is git-ignored. Sheets are working files; the labels that come back are what get committed.

**Frozen trees only.** Every command that takes `--tree` refuses a tree past v0 that Track A hasn't frozen (D-032; `sheets.require_frozen`, Track C's runner check).

## Handing labels in: seal, post the hash, collect

The shared 30 are labeled independently, so nobody sees another person's labels before all three are in. The Track B owner is a labeler too, so filled sheets are never sent to them.

1. **Seal (each person, on their own machine).**

   ```bash
   uv run python -m policylens.labels.batches seal --annotator <h> --tree data/criteria/criteria_tree.v1.json
   ```

   - It imports every started sheet in `.cache/labeling/round1/<h>/` (a sheet with no status filled in is skipped), with the same checks as `labels/sheets.py`. Any problem refuses, naming the sheet.
   - It writes `.cache/labeling/sealed/<h>.jsonl` (git-ignored), sorted, so the same labels always give the same bytes.
   - It prints the shared and single cases complete, and the file's SHA-256.
2. **Post only the hash** in the team chat. Never the file, and never a label.
3. **When all three hashes are posted,** each person shares their file:
   - they copy it to `data/gold/labels/<h>.jsonl`;
   - they push it on a branch of its own, `labels/<h>`, holding only that file.
4. **Collect (the Track B owner).**

   ```bash
   uv run python -m policylens.labels.batches collect --tree data/criteria/criteria_tree.v1.json --expect deva=<sha> teja=<sha> ishan=<sha>
   ```

   - It reads `data/gold/labels/<h>.jsonl` for each annotator.
   - **It refuses unless** each file holds one plan annotator's labels only, its hash is the one that person posted, all three are there, and each has all 30 shared cases complete.
   - It then merges the labels into `data/gold/dev.jsonl`, keyed by (case, criterion, annotator).
   - The hash check proves no file changed after anyone could see another.
5. **Then** `labels/agreement.py` runs on the shared cases (B7.2), with `--unblinded ishan` (D-033).

**Singles handed in later** go the same way: re-seal, post the new hash, share, collect again. Collect still checks the shared cases in every file, and merging replaces only that annotator's labels.

## Status

- **Per annotator:** assigned, started and complete cases. A case is complete when every leaf has that annotator's label.
- **Gold toward 60.** A shared case counts once all three are complete. A single case counts once its annotator is complete.
- **Next step.** Once the shared cases are complete, it says to run `labels/agreement.py`.

## Tests

On fixture cases and generation records in `tmp_path`:
- the 30 shared cases come first in slot order, with a spare in its slot's place;
- the singles are dealt 10/10/10;
- `--annotator` exports only that person's folder, and an unknown handle is refused;
- **seal:**
  - it imports started sheets only, as that annotator, and the same labels give the same hash;
  - a bad sheet is refused, naming the file, and so is an unknown handle;
- **collect** needs all three files, each one person's, matching its posted hash and complete on the 30 shared cases;
- an unblinded annotator gets dev-test singles only, still 10 each, and the shared set is unchanged;
- an unknown unblinded handle, or one that leaves too few blind annotators, is refused;
- too few cases, bad handles and an existing plan are each refused;
- status counts complete shared and single cases correctly, and ignores silver labels.
