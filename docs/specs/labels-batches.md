# Labeling batches (B7.3)

`policylens/labels/batches.py` decides which gold dev cases each person labels, exports their sheets, and reports progress toward the 60 (PLAN.md §9.5, B7.3). It never shows or suggests a label.

```bash
uv run python -m policylens.labels.batches plan --annotators <h1> <h2> <h3>
uv run python -m policylens.labels.batches export --tree <tree.json> --out .cache/labeling/round1
uv run python -m policylens.labels.batches status --tree <tree.json> --labels data/gold/dev.jsonl
```

## The plan: `data/splits/labeling_batches.v1.json`

- **Order.** Gold cases are taken in their slot's assignment order. A spare that replaced a gold slot takes that slot's place (from the generation record's `replaces`). That order is the seeded draw of B6.4, so the batches need no new random draw.
- **Shared, 30.** The first 30 gold cases of `validation` (labeling guide §7). All three annotators label them.
- **Single, 30.** The next 30 gold cases: validation's remaining 10, then dev-test's in order. They are dealt round-robin to the annotators, 10 each.
- **The plan is refused when:**
  - fewer than 60 gold dev cases exist;
  - the annotators aren't exactly 3 distinct short handles (lowercase letters, digits or `-`, at most 12 characters; never names, guide §1);
  - a plan file already exists. It is replaced only with `--replace`, because labels may already point at it.
- **Contents.** The file holds only case IDs, the handles and the rule used. Nothing in it describes a case's content, pool make-up or difficulty.

## Export

- **One folder per annotator** with their shared and single cases, written by `labels/sheets.py`, so they are blind exactly as that tool is.
- **Default output** goes under `.cache/labeling/`, which is git-ignored. Sheets are working files; the labels that come back are what get committed.

## Status

- **Per annotator:** assigned, started and complete cases. A case is complete when every leaf has that annotator's label.
- **Gold toward 60.** A shared case counts once all three are complete. A single case counts once its annotator is complete.
- **Next step.** Once the shared cases are complete, it says to run `labels/agreement.py`.

## Tests

On fixture cases and generation records in `tmp_path`:
- the 30 shared cases come first in slot order, with a spare in its slot's place;
- the singles are dealt 10/10/10;
- too few cases, bad handles and an existing plan are each refused;
- status counts complete shared and single cases correctly, and ignores silver labels.
