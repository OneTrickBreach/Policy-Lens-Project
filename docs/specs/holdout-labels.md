# Holdout gold labels (B9.1, D-048)

**Status (Nov 7):** Built (PR #16); D-048 accepted (PR #18). The steward uses it once, after the freeze (B9.3), in read 1's window ending Nov 10.

`policylens/labels/holdout_labels.py` lets the evaluation steward label the 40 gold holdout cases by hand, as read 1's first step. It opens the holdout only through Track C's read-1 loader. A person runs it in their own terminal, never inside Claude Code.

## When

- **After read 1's pre-registration is merged** (PR #11), with all three approving. The loader checks it.
- **With D-040 and D-044 merged:** the tool refuses otherwise. Labels follow labeling guide §6.
- **In one window ending Nov 10.** The tool refuses after that date.
- **Before any read 1 metric:** the labels are sealed, hashed into the freeze record, and that commit lands first.

## Steps (the steward, outside Claude Code)

**From the read clone only** (`C:\pl-read`, set up after the freeze merges: `docs/specs/holdout-read.md`, "The read clone"). The working trees Claude Code uses leave the guarded paths out, and the loader refuses inside Claude Code anyway. In PowerShell:

```powershell
cd C:\pl-read
git checkout main; git pull
git status                                     # must be clean: the log records the commit
$env:POLICYLENS_HOLDOUT_READ = "read-1"

# 1. The 40 gold cases' charts and blank sheets, in data/cases/holdout/labeling/<you>/
uv run python -m policylens.labels.holdout_labels export --annotator <you> --tree data/criteria/criteria_tree.v1.json

# 2. Label each sheet by hand, as for dev (labeling guide §3 to §6)

# 3. Seal: every sheet checked, written to data/gold/holdout.jsonl only when all 40 are complete
uv run python -m policylens.labels.holdout_labels seal --annotator <you> --tree data/criteria/criteria_tree.v1.json

# 4. Add its SHA-256 to the freeze record, and commit the labels with it, on a branch
uv run python -m policylens.data.cases hash-holdout   # refused unless the 4 frozen files still match
uv run python scripts/data_version.py write           # the freeze record is a data file
git switch -c b/B9.1-gold-holdout-sealed
git add -f data/gold/holdout.jsonl                    # git-ignored, so -f, and only this path
git add data/splits/holdout_hashes.v1.json data/data_version.json
git commit -m "B9.1 Gold holdout labels sealed (read 1, step 1)"
git push -u origin b/B9.1-gold-holdout-sealed
Remove-Item Env:POLICYLENS_HOLDOUT_READ

# 5. Open the PR. Once it merges: git checkout main; git pull here, and only then read 1's
#    metrics (docs/specs/holdout-read.md). How reviewers check it is below.
```

**Reviewing the gold-labels PR (step 5)** without seeing a label (Track C, PR #18 review):
- the file list, which must be exactly the 3 files: `gh pr view <n> --json files`;
- the record's diff, which must add one entry and change none: `git diff origin/main...<branch> -- data/splits/holdout_hashes.v1.json`;
- **never open the PR's "Files changed" tab:** it renders the labels.

In bash, the variable is `export POLICYLENS_HOLDOUT_READ=read-1`, and `unset POLICYLENS_HOLDOUT_READ` afterwards.

**The sealed labels are committed with their hash** (D-031's rule for the frozen files): one commit holds the labels, the record that lists them, and the data version.
- The labels then live in git, not on one laptop, so read 2 (and any re-run of read 1) can open them from a fresh read clone, and the loader can check them against the record.
- The cost is the same as the frozen files': the labels sit in the PR diff, so reviewers check the file list and the record only. The guarded-path hooks and the sparse checkouts keep them out of every Claude Code tree.

## What each command checks

**Export and seal refuse until the record has `frozen_on`** (B9.3), so labeling can't start before the freeze and the cases labeled are the frozen ones.

**Every frozen holdout file is opened through `HoldoutRead("read-1")`:** the cases, the generation records, the manifests and silver labels the tool needs. The sheets the steward fills aren't frozen files; the tool reads them from the guarded `labeling/` folder directly. So, before any frozen file is opened:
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
- **`hash-holdout`** adds `data/gold/holdout.jsonl` once it exists, making 5 files. After the freeze (`freeze-holdout`, B9.3, which stamps `frozen_on` in the record) it is append-only:
  - every file the record lists must still match, or it refuses and leaves the record as it was;
  - the sealed gold labels are the only file it may add, and once added they may not change, so a second, different seal is refused;
  - it hashes the bytes only, not through the loader, so it isn't logged as a read.
- **No model is called.** Stage 1 is a string check, and the module imports no LLM, retrieval or stage-2 code.

## Tests

On synthetic holdout-shaped cases, a fake loader and `tmp_path`:
- export writes the 40 gold cases' charts and blank sheets, skips silver holdout cases, and never overwrites a started folder;
- export and seal refuse after the window, and without exactly 40 gold cases;
- export and seal refuse until the freeze record has `frozen_on`;
- seal needs every case complete and every sheet present, and writes sorted, LF-only labels whose hash it returns;
- the dev sheet import still refuses holdout cases;
- the command is refused by the loader before any holdout file, inside Claude Code and without read 1 named twice;
- the module calls no model and names holdout paths only through config;
- `hash-holdout` adds the gold labels once they exist;
- the freeze stamps the record once, and only when every file matches it;
- after the freeze, `hash-holdout` adds only the gold labels, and refuses a changed frozen file, a re-seal or any other file, leaving the record as it was.
