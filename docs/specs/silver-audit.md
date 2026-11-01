# The silver audit (B8.1)

`policylens/labels/audit.py` has two people check 80 seeded silver dev cases, 20% of all ~400 silver, against the case text, label by label. It then reports whether the case error rate is within 5% (PLAN.md §9.5, item 6). No model is involved. A verdict is an audit record, never a gold label (D-007).

```bash
uv run python -m policylens.labels.audit sample --checkers deva teja ishan   # 80 from train
uv run python -m policylens.labels.audit export --tree data/criteria/criteria_tree.v1.json
uv run python -m policylens.labels.audit import --checker <h> --tree <tree> <sheet.csv> ...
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

Only after silver dev is rewritten on tree v1 (G3, Phase 2 checkpoint), and before the Week 9 freeze. Until then, silver dev cites the old order documents. Nobody runs `sample` or `export` on real data before that rewrite.

## The sample: `data/splits/silver_audit.v1.json`

- **Size and source.** 80 cases, 20% of all ~400 silver, which meets Appendix A's "20% audited" with no holdout case (team decision, Nov 1). By default they all come from silver train, which has 120:
  - **not dev-test,** which stays unread until every rule and configuration is frozen (experiment cards, Week 9). Tree v1's freeze covers the criteria only;
  - **not validation,** whose templates are the gold validation cases' too. Reading its silver manifests would show the gold labelers how those templates were planted, the exposure D-033 describes.

  `--partitions` can name others; the sample is then shared in proportion to their sizes.
- **What it doesn't cover.** Train cases carry train templates only. So a realization error specific to another partition's templates wouldn't show. The order, the rendered record and the untemplated note sentences are written the same way in every partition.
- **The draw.** Cases are ordered by a hash of the seed (`silver-audit-v1`) and the case ID, not by file order.
- **Checkers.** The drawn cases go to the three checker pairs in turn (deva–teja, deva–ishan, teja–ishan). Each person checks 53 or 54 cases: at about 15 minutes a case, some 13 hours each.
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

**`import` checks:**
- the columns;
- that the checker is in the plan and each case is theirs;
- that every leaf appears exactly once;
- that each verdict is one of the four;
- that `WRONG_STATUS` names a status other than silver's, and that only `WRONG_STATUS` names a different status;
- that every verdict other than `OK` has a note;
- that silver's status is still the one exported. If silver was rewritten since, export again.

Verdicts go to `data/audit/silver_audit.jsonl` (committed), keyed by case, leaf and checker.

## Settling

`settle` writes the units where the two checkers' verdicts (or correct statuses) differ, showing both. The pair settles each one together, with a note. `import-settled` accepts only disputed units, and writes them to `data/audit/silver_audit_settled.jsonl`.

## The report

- **The unit is the case.** A case is in error when any of its 10 labels' final verdict isn't `OK`. With no case in error, 80 cases bound the case error rate at 4.6% (Wilson, 95%). One case in error gives 6.7%, which fails. The per-label rate over 800 labels is reported beside it.
- **An error** is a final verdict other than `OK`. The final verdict is the agreed one, or the settled one.
- **The line:**
  - `PASS` when the 95% Wilson upper bound on the case error rate is 5% or lower;
  - `FAIL`, with "fix the generator before the Week 9 freeze", when it is higher;
  - `INCOMPLETE` while verdicts are missing or units are unsettled.
- **Also reported:**
  - the rate by criterion, by partition and by error type;
  - the per-label rate;
  - the checkers' agreement: raw, κ over the four verdicts, and κ over `OK` vs not.
- **Why the case.** Labels within one case aren't independent, so the case is the honest unit. The per-label rate shows where the errors are.
- **Output.** It is written to `data/audit/silver_audit_report.json`, and a summary is printed.
- **If it fails.** The report's error types say what to fix. A generator rule costs nothing. Regenerating notes costs paid calls and needs the Track B owner's OK first.

## Tests

On fixture cases and `tmp_path` only:
- the sample is 80 seeded train cases by default, doesn't depend on file order, shares other partitions in proportion, refuses too few cases, and deals the pairs in turn;
- bad checkers, a holdout partition and an existing plan are each refused;
- `export` writes each checker's charts and sheets, and refuses a gold case, a holdout case or a missing silver label before writing;
- `import` accepts a filled sheet and refuses each bad verdict, a stale export, a case that isn't the checker's, and a missing leaf;
- merging is keyed, sorted and idempotent;
- disputed units are listed and settled, and only disputed units with a note are accepted;
- the pass line: 80 cases with none in error pass (4.6%), one case in error fails; the report waits for missing verdicts and unsettled units;
- the module never names a holdout path.
