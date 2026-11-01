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

- **Each person exports their own sheets** on their own machine, with `--annotator <their handle>`. The export reads only committed files (the dev cases, the plan and the frozen tree), and it is deterministic: Track C's `--annotator teja` export matched Track B's byte for byte on Nov 1. So no case text is sent between people.
- **One folder per annotator** with their shared and single cases, written by `labels/sheets.py`, so they are blind exactly as that tool is.
- **When.** After tree v1 is frozen, with `--tree data/criteria/criteria_tree.v1.json`, because labels name the tree's leaves. A test export with tree v0 on Oct 31 wrote 40 cases per annotator, and was deleted.
- **Default output** goes under `.cache/labeling/`, which is git-ignored. Sheets are working files; the labels that come back are what get committed.

## Status

- **Per annotator:** assigned, started and complete cases. A case is complete when every leaf has that annotator's label.
- **Gold toward 60.** A shared case counts once all three are complete. A single case counts once its annotator is complete.
- **Next step.** Once the shared cases are complete, it says to run `labels/agreement.py`.

## Tests

On fixture cases and generation records in `tmp_path`:
- the 30 shared cases come first in slot order, with a spare in its slot's place;
- the singles are dealt 10/10/10;
- `--annotator` exports only that person's folder, and an unknown handle is refused;
- an unblinded annotator gets dev-test singles only, still 10 each, and the shared set is unchanged;
- an unknown unblinded handle, or one that leaves too few blind annotators, is refused;
- too few cases, bad handles and an existing plan are each refused;
- status counts complete shared and single cases correctly, and ignores silver labels.
