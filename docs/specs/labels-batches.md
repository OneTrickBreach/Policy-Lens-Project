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

## Round 2: relabel C2, C10 and C15 under D-040

Round 1 left C2, C10 and C15 below κ 0.70 on the shared 30. The team settled the readings in one call (Track A's D-040), so round 2 relabels those three leaves under the fix.

**The plan: `data/splits/labeling_batches.v1.round2.json`** (committed), written by `plan-round2` from round 1's plan. It holds case IDs and handles only.
- **`relabel`:** round 1's 30 shared cases. Everyone relabels the three leaves.
- **`single`:** each annotator's 10 singles, as in round 1. Each relabels their own, so `dev.jsonl` doesn't keep round-1 readings of the three leaves on 30 cases.
- **`fresh`:** the next 15 gold cases by slot order that round 1 didn't use. All three label the three leaves on them. Nobody has discussed them, so their κ measures D-040 itself. The call went through the 28 disputed cases with everyone's quotes, so round-2 κ on `relabel` shows only that the team now reads D-040 alike.
  - Round 1 used all 40 validation gold cases, so the fresh ones are dev-test (`fresh_partitions`). Nobody saw dev-test's manifests, so all three pairs are blind there.
- **`shared`** is `relabel` plus `fresh`: everyone labels both. **`leaves`** are the three leaves, and **`rubric`** is `D-040`.

**What changes from round 1:**
- **Sheets hold the round's leaves only,** each once, blank. Your round-1 labels aren't shown, so they can't anchor you: don't open your round-1 sealed file while you relabel.
- **Export refuses until `rubric`'s decision is merged** (`docs/decisions/D-040-*.md`), since round 2 labels under it. The guide mirrors D-040 before anyone exports.
- **Its own paths:** sheets in `.cache/labeling/round2/<you>/`, sealed files in `.cache/labeling/sealed/round2/`, shared files in `data/gold/labels/round2/<you>.jsonl`. Round 1's files stay committed and unchanged, so round-1 κ can always be rerun.
- **Collect** checks each file the same way, complete on all 45 shared cases. Then:
  - relabel and single labels merge into `data/gold/dev.jsonl`, each replacing that unit's round-1 label;
  - fresh labels go to `data/gold/fresh.round2.jsonl`. They cover three leaves only, and every case in `dev.jsonl` is labeled on every leaf.

```bash
# the Track B owner, once:
uv run python -m policylens.labels.batches plan-round2
# each annotator, once D-040 is merged and the guide mirrors it:
uv run python -m policylens.labels.batches export --round 2 --tree data/criteria/criteria_tree.v1.json --annotator <you>
uv run python -m policylens.labels.batches seal --round 2 --annotator <you> --tree data/criteria/criteria_tree.v1.json
# post the hash; once all three are posted, push data/gold/labels/round2/<you>.jsonl on labels/<you>
# the Track B owner:
uv run python -m policylens.labels.batches collect --round 2 --tree data/criteria/criteria_tree.v1.json --expect deva=<sha> teja=<sha> ishan=<sha>
uv run python -m policylens.labels.agreement --labels data/gold/fresh.round2.jsonl --tree data/criteria/criteria_tree.v1.json --plan data/splits/labeling_batches.v1.round2.json --part fresh --unblinded ishan
uv run python -m policylens.labels.agreement --labels data/gold/dev.jsonl --tree data/criteria/criteria_tree.v1.json --plan data/splits/labeling_batches.v1.round2.json --part relabel --unblinded ishan
```

**What gets reported for the three leaves:** round-1 κ, as the agreement before the fix; κ on `fresh`, as the agreement under D-040; κ on `relabel`, with the caveat above. On the fresh cases `--unblinded ishan` stars nothing, since they're dev-test.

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
- status counts complete shared and single cases correctly, and ignores silver labels;
- **round 2:**
  - its plan relabels round 1's shared and singles and adds fresh cases round 1 never used, and too few fresh cases are refused;
  - its paths are its own, and round 1 keeps its paths;
  - its leaves must be tree leaves;
  - export refuses until its rubric decision is merged, and writes the round's leaves only;
  - seal and collect cover the round's leaves on all 45 shared cases, and a sheet with another leaf is refused;
  - a relabel replaces the round-1 label in `dev.jsonl`, other leaves keep theirs, and fresh labels stay out of it.
