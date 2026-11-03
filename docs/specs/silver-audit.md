# The silver audit (B8.1)

`policylens/labels/audit.py` has two people check 80 seeded silver train cases, 20% of all ~400 silver, against the case text, label by label (PLAN.md §9.5, item 6). Two rates come out of it, each backing its own claim ("The report"). No model is involved. A verdict is an audit record, never a gold label (D-007).

```bash
uv run python -m policylens.labels.audit sample --checkers deva teja ishan   # 80 from train
uv run python -m policylens.labels.audit export --tree data/criteria/criteria_tree.v1.json --checker <you> --seal-hash <your posted hash>
uv run python -m policylens.labels.audit seal --checker <you> --tree <tree>
uv run python -m policylens.labels.audit collect --tree <tree> --expect deva=<sha> teja=<sha> ishan=<sha>
uv run python -m policylens.labels.audit settle --tree <tree>
uv run python -m policylens.labels.audit import-settled --tree <tree> .cache/audit/settle.csv
uv run python -m policylens.labels.audit report --tree <tree>
```

## Scope: dev silver only

The team decided on Nov 1 that the audit covers the 200 silver dev cases only, never holdout silver.
- **Why.** Auditing holdout silver would mean people reading holdout text outside the scheduled reads (D-008).
- **Why that's enough.** Holdout silver comes from the same generator and rules, so the dev rate estimates it.
- **Where it's stated.** The datasheet says so (`docs/datasheet.md`), and so does the plan file's `scope`.
- **What the code reads.** It reads only the dev case files and `data/gold/silver_dev.jsonl`.
  - `sample` refuses any partition but train, validation and dev-test.
  - `export` refuses any case that isn't a silver dev case.

## When it runs

- **After silver dev is on tree v1** (G3, Nov 1), and before the Week 9 freeze.
- **Each checker audits only after sealing all their gold labels,** the shared and the singles (`batches seal`). `export` enforces it: it takes `--checker` and `--seal-hash`, and refuses unless that checker's sealed file on the machine matches the posted hash (whole, or its first 8 or more characters) and holds every one of their gold cases. It writes only that checker's folder. An audit sheet shows silver labels and planted spans, and train's are generator output like every gold case's. So nobody sees one before their own gold labels are final.
- **What a fix touches.**
  - **A silver-rule fix** changes silver only: `silver.py` or the concept map, rerun with 0 model calls. The cases and every gold label stay as they are.
  - **Regenerating notes** would change gold cases' text too, which voids their gold labels and means labeling them again. It also costs paid calls. So it is the last resort, and it needs the Track B owner's and the team's OK.

## The sample: `data/splits/silver_audit.v1.json`

- **Size and source.** 80 cases, 20% of all ~400 silver, which meets Appendix A's "20% audited" with no holdout case (team decision, Nov 1). By default they all come from silver train, which has 120:
  - **not dev-test,** which stays unread until every rule and configuration is frozen (experiment cards, Week 9). Tree v1's freeze covers the criteria only;
  - **not validation,** whose templates are the gold validation cases' too. Reading its silver manifests would show the gold labelers how those templates were planted, the exposure D-033 describes.

  `--partitions` can name others; the sample is then shared in proportion to their sizes.
- **What it doesn't cover.** Train cases carry train templates only. So a realization error specific to another partition's templates wouldn't show. The order, the rendered record and the untemplated note sentences are written the same way in every partition. Train orders are written from wording bank A only (D-034). Silver reads the order through its spans' roles and items, not its words, and a test builds the same orders from both banks and requires identical silver plans, using every bank wording (`test_silver_reads_bank_a_and_bank_b_orders_alike`). So the train audit's rate carries over to bank-B orders in dev-test and the holdout.
- **The draw.** Cases are ordered by a hash of the seed (`silver-audit-v1`) and the case ID, not by file order.
- **Checkers.** The drawn cases go to the three checker pairs in turn (deva–teja, deva–ishan, teja–ishan). That is about 53 checks each, some 13 hours at about 15 minutes a case.
- **Contents.** Case IDs, partitions, pairs, the seed, the rule and the scope. An existing plan is replaced only with `--replace`, because verdicts may point at it.

## Export

- **One folder per checker** under `.cache/audit/`, which is git-ignored. Each assigned case gets:
  - `<case>.md`: the chart, as the labeling sheets render it;
  - `<case>.audit.csv`: one row per leaf, with the claim, silver's status and silver's evidence (stance/support, document, offset and quote), then three blank columns for the checker.
- **Refusals.** It writes nothing if a planned case is missing, isn't silver dev, or lacks a silver label on a leaf.

## Verdicts

Each leaf gets one verdict:

| Verdict | Meaning |
|---|---|
| `OK` | silver's status and evidence are what the chart supports |
| `WRONG_STATUS` | the status is wrong; `correct_status` names the right one |
| `WRONG_EVIDENCE` | a quote's stance or support is wrong, though the status may stand |
| `MISSED_EVIDENCE` | the chart has a deciding passage silver doesn't cite, such as text the generator wrote without being asked |

**Every sealed sheet is checked** (`seal`, through `import_sheet`):
- the columns;
- that the checker is in the plan and each case is theirs;
- that every leaf appears exactly once;
- that each verdict is one of the four;
- that `WRONG_STATUS` names a status other than silver's, and that only `WRONG_STATUS` names a different status;
- that every verdict other than `OK` has a note;
- that silver's status is still the one exported. If silver was rewritten since, export again.

A sheet with no verdict filled in isn't started and is skipped. Any problem in a started sheet refuses the whole seal, naming the sheet and line, and writes nothing.

## Handing verdicts in: seal, post the hash, collect

The two checkers of a case judge it independently, so nobody sees another's verdicts before all three checkers are in. This is the same hand-in as the gold labels (`docs/specs/labels-batches.md`). There is no command that writes verdicts unsealed.

1. **Seal (each checker, on their own machine).**

   ```bash
   uv run python -m policylens.labels.audit seal --checker <you> --tree data/criteria/criteria_tree.v1.json
   ```

   - It reads every started sheet in `.cache/audit/round1/<you>/`, with the checks above.
   - It writes `.cache/audit/sealed/<you>.jsonl` (git-ignored), sorted, so the same verdicts give the same bytes.
   - It prints how many of your cases are finished, and the file's SHA-256.
2. **Post only the hash** in the team chat. Never the file, a sheet or a verdict.
3. **When all three hashes are posted,** each checker shares their file:
   - copy it to `data/audit/verdicts/<you>.jsonl`;
   - push it on a branch of its own, `audit/<you>`, holding only that file.
4. **Collect (the Track B owner).**

   ```bash
   uv run python -m policylens.labels.audit collect --tree data/criteria/criteria_tree.v1.json --expect deva=<sha> teja=<sha> ishan=<sha>
   ```

   - It reads `data/audit/verdicts/<h>.jsonl` for each checker.
   - **It refuses unless** each file holds one checker's verdicts only, its hash is the one that checker posted, all three are there, and each covers every leaf of every one of that checker's cases.
   - It then merges the verdicts into `data/audit/silver_audit.jsonl` (committed), keyed by case, leaf and checker.
5. **Then** `settle`, and `report`.

**For Teja and Ishan**, in the labeling checkout, after sealing their gold labels. This is for Teja; Ishan uses `ishan`:

```bash
uv run python -m policylens.labels.audit export --tree data/criteria/criteria_tree.v1.json --checker teja --seal-hash <your posted gold hash>
# ... fill the 53 sheets in .cache/audit/round1/teja/ ...
uv run python -m policylens.labels.audit seal --checker teja --tree data/criteria/criteria_tree.v1.json
# post the printed sha256; once all three are posted:
mkdir -p data/audit/verdicts && cp .cache/audit/sealed/teja.jsonl data/audit/verdicts/teja.jsonl
git switch -c audit/teja && git add data/audit/verdicts/teja.jsonl
git commit -m "B8.1 Teja's sealed audit verdicts" && git push origin audit/teja
```

## Settling

`settle` writes the units where the two checkers' verdicts (or correct statuses) differ, showing both. The pair settles each one together, with a note. `import-settled` accepts only disputed units, and writes them to `data/audit/silver_audit_settled.jsonl`.

## The report

- **An error** is a final verdict other than `OK`. The final verdict is the agreed one, or the settled one.
- **Which rate backs which claim:**

  | Rate | Over | Backs | Pass line |
  |---|---|---|---|
  | **Outcome change** (the headline) | the 80 cases | "silver gives the right outcome": the claim results scored on silver rest on | Each case's outcome is derived from silver, and again from silver with its `WRONG_STATUS` corrections (`decide.status_outcome`, tree v1 and its red flags, which `report` requires). `PASS` when the Wilson upper bound on the share that changes is 5% or lower: 0 of 80 gives 4.6%, and one changed outcome fails |
  | **Per label** | 800 labels | the generator-fix decision (PLAN.md §9.5) | Above 5% (Wilson upper; up to 27 wrong labels pass): fix the generator before the Week 9 freeze |
  | **Any error, per case** | the 80 cases | nothing on its own; it shows how errors cluster | reported beside the others |

- **`INCOMPLETE`** while verdicts are missing or units are unsettled.
- **Why the outcome is the headline.** Silver's purpose in the results is outcomes, and most label errors (a quote's support, a missed passage) leave the outcome as it is. Labels within one case aren't independent, so the per-label rate backs only the decision to fix the generator.
- **Also reported:**
  - the per-label rate by criterion, by partition and by error type;
  - the checkers' agreement: raw, κ over the four verdicts, and κ over `OK` vs not.
- **Output.** It is written to `data/audit/silver_audit_report.json`, and a summary is printed.
- **If the generator line fails.** The error types say what to fix. A silver rule is fixed first ("When it runs").

## Tests

On fixture cases and `tmp_path` only:
- the sample is 80 seeded train cases by default, doesn't depend on file order, shares other partitions in proportion, refuses too few cases, and deals the pairs in turn;
- bad checkers, a holdout partition and an existing plan are each refused;
- `export` writes each checker's charts and sheets, and refuses a gold case, a holdout case or a missing silver label before writing;
- a sheet's checks: each bad verdict, a stale export, a case that isn't the checker's and a missing leaf are refused;
- `seal` imports started sheets only, with a stable hash, and refuses a bad sheet (naming it) and an unknown checker;
- `collect` needs all three files, each one checker's, matching its posted hash and complete;
- there is no unsealed `import` command;
- merging is keyed, sorted and idempotent;
- disputed units are listed and settled, and only disputed units with a note are accepted;
- **the headline:** 0 of 80 changed outcomes pass (4.6%) and one fails, and errors that change no outcome leave it passing;
- **the generator line:** per label, up to the Wilson limit (5 of 240 on the fixture tree, 27 of 800 on tree v1); the report waits for missing verdicts and unsettled units;
- the module never names a holdout path.
