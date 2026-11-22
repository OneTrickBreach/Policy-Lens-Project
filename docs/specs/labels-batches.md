# Labeling batches (B7.3)

**Status (Nov 7):** Round 1 (60 gold dev cases) and round 2a collected. Round 2b opens after the row freeze (D-042).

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

Round 1 left C2, C10 and C15 below κ 0.70 on the shared 30. The team settled the readings in one call (Track A's D-040), so round 2 relabels those three leaves under the fix. It comes in two parts, because dev-test is labeled only after every row owner freezes their rows (experiment cards, "By people"; D-042).

| | 2a: now, once D-040 merges | 2b: after the row freeze |
|---|---|---|
| Plan | `labeling_batches.v1.round2a.json` | `labeling_batches.v1.round2b.json` |
| Shared (all three) | round 1's 30, on the three leaves (`relabel`) | 15 unused dev-test gold cases, **on every leaf** (`fresh`) |
| Singles | each person's validation singles, on the three leaves: deva 5, teja 5, ishan 0 (D-033) | each person's dev-test singles, on the three leaves; plus the other 5 unused cases on every leaf, dealt round-robin: deva 7, teja 7, ishan 11 in all |
| Opens when | D-040's and D-044's records are merged | the same, **and** the row freeze record is complete |

Together the two parts relabel every round-1 unit of the three leaves exactly once. 2b also labels the 20 dev-test gold cases round 1 didn't use, which brings gold to 80.

**The plans** are written once by `plan-round2`, from round 1's. They hold case IDs and handles only.
- `leaves` are the three leaves; `full` lists the cases labeled on every leaf; `rubric` is `D-040` and `D-044` (Track A's C10 reading of a clinical question asking for the cause of a red-flag finding it names).
- 2b also has `opens_after`.

**What changes from round 1:**
- **Each case's sheet holds its own leaves:** the three leaves, or every leaf for a `full` case. Each leaf appears once, blank. Your round-1 labels aren't shown, so they can't anchor you: don't open your round-1 sealed file while you relabel.
- **Export and collect refuse until the round is open.** Every `rubric` decision's record (`docs/decisions/D-040-*.md`, `D-044-*.md`) must be merged, and the guide mirrors them before anyone exports. For 2b, the row freeze record must also be complete: `evals/row_freeze.json` (Track C's `policylens/eval/row_freeze.py`) holds all 11 card rows, and no frozen file has changed since (`row_freeze.complete()`). Until then the export refuses, naming the rows not frozen yet and any frozen file that changed.
- **Its own paths:**
  - sheets in `.cache/labeling/round2a/<you>/`;
  - sealed files in `.cache/labeling/sealed/round2a/`;
  - shared files in `data/gold/labels/round2a/<you>.jsonl`;
  - likewise for 2b.
  
  Round 1's files stay committed and unchanged, so round-1 κ can always be rerun.
- **Collect** checks each file the same way, complete on the round's shared cases. It then merges into `data/gold/dev.jsonl`: a relabel replaces that unit's round-1 label, and other leaves keep theirs.

```bash
# the Track B owner, once:
uv run python -m policylens.labels.batches plan-round2
# each annotator, once the round is open:
uv run python -m policylens.labels.batches export --round 2a --tree data/criteria/criteria_tree.v1.json --annotator <you>
uv run python -m policylens.labels.batches seal --round 2a --annotator <you> --tree data/criteria/criteria_tree.v1.json
# post the hash; once all three are posted, push data/gold/labels/round2a/<you>.jsonl on labels/<you>
# the Track B owner:
uv run python -m policylens.labels.batches collect --round 2a --tree data/criteria/criteria_tree.v1.json --expect deva=<sha> teja=<sha> ishan=<sha>
uv run python -m policylens.labels.agreement --labels data/gold/dev.jsonl --tree data/criteria/criteria_tree.v1.json --plan data/splits/labeling_batches.v1.round2a.json --part relabel --unblinded ishan
# after 2b's collect: kappa on the 15 fresh cases, every leaf
uv run python -m policylens.labels.agreement --labels data/gold/dev.jsonl --tree data/criteria/criteria_tree.v1.json --plan data/splits/labeling_batches.v1.round2b.json --part fresh
```

**A ruling that comes after someone sealed** (D-044 came after Teja sealed 2a):
- Nobody has shared a file yet, so the round is still independent. Each person who sealed reopens their own sheets, re-reads **C10 on every sheet** under the new ruling, changes what it changes, and seals again. Each person who hasn't sealed labels under it from the start.
- **A new seal replaces the old hash:** post the new one and say it replaces the earlier one. Collect takes the hashes passed to `--expect`, so pass each person's latest.
- **Never** change a leaf the ruling doesn't touch while you're in there. A re-read is for the ruling only.

**Round 2a's hand-in, as it happened (Nov 3).** Teja pushed her round-2a file to `labels/teja` before all three 2a hashes were posted, and before D-044 led her to re-seal.
- **Nobody opens `labels/teja`** (no checkout, diff, log or pull of it) until all three have sealed and posted their hashes. Then the files are shared as usual.
- **Collect uses Teja's re-sealed file and hash,** the one sealed under D-044. The early file isn't the posted hash, so collect would refuse it anyway.

**What gets reported for the three leaves:**
- **round-1 κ:** the agreement before the fix;
- **2a's `relabel` κ:** the call went through the 28 disputed cases with everyone's quotes, so it shows only that the team now reads D-040 alike;
- **2b's `fresh` κ:** the agreement under D-040 on cases nobody discussed, on every leaf. Nobody saw dev-test's manifests, so all three pairs are blind there. If a leaf is still below 0.70, that is reported as a limitation, not rewritten (D-042).

## The adversarial copies: `--round adversarial` (B10.1)

The 42 copies are a round of their own: `plan-adversarial` writes `data/splits/labeling_batches.v1.adversarial.json`, and `export`, `seal`, `status` and `collect` take `--round adversarial`.
- **Cases and labels:** the round reads `data/cases/dev/adversarial.jsonl` and collects into `data/gold/adversarial_dev.jsonl`, under `.cache/labeling/adversarial/` and `data/gold/labels/adversarial/`.
- **Sheets:** blank for a silver source's copy; pre-filled from the source's settled gold for a gold source's copy, once round 2b is collected (`collected`).
- **One labeler per copy:** no shared copies, so no κ.
- **At most one copy of a silver source per person** (Nov 21), except the two sources deva labeled before the re-deal (`ADVERSARIAL_READ_TOGETHER`, disclosed). A gold source's copies go to one person other than its single labeler.

See `docs/specs/adversarial-subset.md`, "Labeling the copies".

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
  - 2a relabels the shared 30 and the validation singles only, with no validation single for the unblinded annotator;
  - 2b relabels the dev-test singles and labels the unused gold cases in full, 15 shared and the rest dealt; between them, 2a and 2b relabel every round-1 unit once;
  - too few unused cases are refused;
  - each round has its own paths, and round 1 keeps its paths;
  - a case's leaves are the round's, or every leaf for a `full` case, and a plan leaf outside the tree is refused;
  - 2a opens once D-040 and D-044 are both merged, and 2b only once the row freeze record is also complete: a missing row or a changed frozen file keeps it shut;
  - export writes each case's leaves;
  - seal and collect cover each case's leaves on the round's shared cases, and a sheet with another leaf is refused;
  - a relabel replaces the round-1 label in `dev.jsonl`, and other leaves keep theirs.
