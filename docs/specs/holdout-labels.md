# Holdout gold labels (B9.1, D-048)

`policylens/labels/holdout_labels.py` lets the evaluation steward label the 40 gold holdout cases by hand, as read 1's first step. It opens the holdout only through Track C's read-1 loader. A person runs it in their own terminal, never inside Claude Code.

## When

- **After read 1's pre-registration is merged** (PR #11), with all three approving. The loader checks it.
- **With D-040 and D-044 merged:** the tool refuses otherwise. Labels follow labeling guide §6.
- **In one window ending Nov 10.** The tool refuses after that date.
- **Before any read 1 metric:** the labels are sealed, hashed into the freeze record, and that commit lands first.

## Steps (the steward, outside Claude Code)

```bash
git switch main && git pull --ff-only          # a clean tree: the log records the commit
export POLICYLENS_HOLDOUT_READ=read-1

# 1. The 40 gold cases' charts and blank sheets, in data/cases/holdout/labeling/<you>/
uv run python -m policylens.labels.holdout_labels export --annotator <you> --tree data/criteria/criteria_tree.v1.json

# 2. Label each sheet by hand, as for dev (labeling guide §3 to §6)

# 3. Seal: every sheet checked, written to data/gold/holdout.jsonl only when all 40 are complete
uv run python -m policylens.labels.holdout_labels seal --annotator <you> --tree data/criteria/criteria_tree.v1.json

# 4. Add its SHA-256 to the freeze record, and commit only that file
uv run python -m policylens.data.cases hash-holdout
git add data/splits/holdout_hashes.v1.json
git commit -m "B9.1 Gold holdout labels sealed (read 1, step 1)" && git push

# 5. Only then: read 1's metrics, per docs/specs/holdout-read.md
```

## What each command checks

**Every command opens the holdout through `HoldoutRead("read-1")`.** So, before any holdout file is opened:
- `read-1` is named twice: as the command's read, and in `POLICYLENS_HOLDOUT_READ`;
- it's refused inside Claude Code (`CLAUDECODE`);
- `evals/preregistration/read-1.md` is merged and isn't a draft;
- the working tree is clean;
- `holdout.jsonl` matches the freeze record.

Every open appends a line to `evals/holdout_reads.log`.

- **`export`:**
  - It writes each gold-pool holdout case's chart and a blank sheet, the dev sheet's columns with no silver label and no manifest.
  - It refuses unless there are exactly 40 gold cases, and won't write over a folder that already holds sheets.
  - The folder, `data/cases/holdout/labeling/`, is under the guarded, git-ignored holdout tree, so Claude Code's hooks block it and `git add -A` can't commit it.
- **`seal`:**
  - It imports every sheet with the dev sheets' checks: stage 1 verbatim quotes, the status and evidence rules, every leaf once. It accepts holdout cases only (`import_sheet(split="holdout")`); the dev tools still refuse them.
  - It writes `data/gold/holdout.jsonl` only when all 40 cases are complete on every leaf.
  - It prints the file's SHA-256. Problems are listed in the steward's terminal only.
- **`hash-holdout`** adds `data/gold/holdout.jsonl` once it exists, making 5 files. Before labeling it still covers the other 4.
- **No model is called.** Stage 1 is a string check, and the module imports no LLM, retrieval or stage-2 code.

## Tests

On synthetic holdout-shaped cases, a fake loader and `tmp_path`:
- export writes the 40 gold cases' charts and blank sheets, skips silver holdout cases, and never overwrites a started folder;
- export and seal refuse after the window, and without exactly 40 gold cases;
- seal needs every case complete and every sheet present, and writes sorted, LF-only labels whose hash it returns;
- the dev sheet import still refuses holdout cases;
- the command is refused by the loader before any holdout file, inside Claude Code and without read 1 named twice;
- the module calls no model and names holdout paths only through config;
- `hash-holdout` adds the gold labels once they exist.
